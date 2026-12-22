# Data lake layout

The data lake is where everything the platform collects lands before anyone analyzes it.
This document says where each dataset goes, in which format, how it is partitioned, and how
a pipeline that runs twice avoids writing the same data twice.

This is the design only. The lake itself is built in the next ticket.

## Overview

| Source | Pipeline | Datasets | Lands |
| --- | --- | --- | --- |
| Sensors, through Kafka | streaming | 1 | all the time |
| Postgres | batch | 11 tables | once a day |
| Finance files | batch | 5 files | once a day |

There is one bucket, `urban-green-lake`, with three zones:

| Zone | What it holds | Built from |
| --- | --- | --- |
| `bronze/` | Data as it arrived, values unchanged | the sources |
| `silver/` | Cleaned data, no duplicates, correct types | bronze |
| `gold/` | Answers that are ready for a report | silver |

Example: a broken sensor sends 999 degrees. Bronze keeps the 999, silver leaves it out, and
gold computes its average without it. If a cleaning rule turns out to be wrong, we fix the
rule and rebuild silver from bronze.

Only bronze is filled in this module. Silver and gold are our current plan, and we expect to
revise them when the warehouse work begins.

## Path naming convention

Every path has the same shape:

```text
s3://urban-green-lake/<zone>/<dataset>/<partition>=<value>/
```

- Names are lower case with underscores. Keys are case sensitive, so `Readings/` and
  `readings/` would be two different places.
- A table from Postgres keeps its table name. A finance file keeps its file name.
- Partition folders use `name=value`, which Spark recognizes as a column by itself.
- Dates are written `YYYY-MM-DD`, months `YYYY-MM`. All of them are in UTC, so every day has
  24 hours and does not depend on daylight saving time.
- A dataset too small to split has no partition folder.
- Where Spark writes, the path ends at the folder. Spark chooses the names of the files
  inside, so nothing may depend on them.
- The daily batch jobs copy little data and do not need Spark. They write one file per folder,
  named after the dataset.

A job that runs again never adds a second copy next to the first. It replaces a folder or a
file that it can work out before it starts.

The name of the partition says which time it means:

| Partition | Meaning |
| --- | --- |
| `date` | the day a reading was taken |
| `sent_date` | the day Kafka says a message was sent |
| `extract_date` | the day a batch job ran for |
| `batch_id` | the number Spark gives to one batch of messages |
| `month`, `year` | the period the rows describe |

## Bronze

### Sensor readings

```text
bronze/readings/date=2026-10-01/batch_id=128/
```

**Format.** Parquet, with values unchanged. Raw means that we do not correct the data, not
that we keep the original encoding. A message has `event_id`, `serial_number`, `recorded_at`
and `value`. Each row also keeps the time Kafka recorded, the Kafka partition and the offset.

**Partitioning.** By the day in `recorded_at`, when the reading was taken. A reading taken at
23:50 on 1 October that arrives at 01:30 on 2 October belongs to `date=2026-10-01`. If we
used the arrival time, a query for 1 October would miss it, and years of history would all
land in the day they were loaded.

**Why a day.** 525 sensors reporting every 10 minutes make 75,600 readings a day, which we
estimate at 2 to 4 MB in Parquet. A day matches the time ranges readers ask for.

**The history.** The simulator first sends about 1.3 million older readings, one per sensor
per day. Those days hold only 525 rows each, which is small for a partition. We accept that
to have one rule for all readings. The history should be loaded in large batches, so that
each old day gets few files.

**Running again.** Spark numbers the batches of a streaming job and saves, in its checkpoint,
which messages belong to each number. If the job fails after writing batch 128, it runs batch
128 again with the same messages, as long as Kafka still holds them. The job writes each batch
with `foreachBatch` and replaces the folder `batch_id=128` in every day the batch touches, so
nothing is written twice.

Late readings are safe too. They arrive in a later batch, which has its own folder and does not
touch what is already there.

This depends on the checkpoint. If it is lost, the numbers start again from 0 and the job could
replace old folders, so the checkpoint must never be deleted on its own.

**The cost.** If the job writes every 10 minutes, it makes 144 folders a day with at least one
small file in each. Bronze accepts this. Readers who want a range of time should use silver,
which has one file per day.

### Rejected readings

```text
bronze/readings_rejected/sent_date=2026-10-01/batch_id=128/
```

A message that does not fit the schema, such as text where a number should be, goes here so
that nothing is lost. The original message is kept as text in one column. These messages may
have no usable `recorded_at`, so this is the one place where we partition by the time Kafka
recorded. A rerun replaces the `batch_id` folder, as above.

A value that is wrong but has the right type, like 999, is not rejected. It stays in
`readings`.

### Postgres tables

Each run copies only the rows that changed during one day, by `updated_at`. A delete sets
`is_deleted` and `updated_at`, so deleted rows are copied like any other change.

| Table | Example path |
| --- | --- |
| `roles` | `bronze/roles/extract_date=2026-10-01/roles.parquet` |
| `quality_grades` | `bronze/quality_grades/extract_date=2026-10-01/quality_grades.parquet` |
| `sensor_types` | `bronze/sensor_types/extract_date=2026-10-01/sensor_types.parquet` |
| `infrastructure_types` | `bronze/infrastructure_types/extract_date=2026-10-01/infrastructure_types.parquet` |
| `growing_system_types` | `bronze/growing_system_types/extract_date=2026-10-01/growing_system_types.parquet` |
| `crop_categories` | `bronze/crop_categories/extract_date=2026-10-01/crop_categories.parquet` |
| `cities` | `bronze/cities/extract_date=2026-10-01/cities.parquet` |
| `farms` | `bronze/farms/extract_date=2026-10-01/farms.parquet` |
| `crops` | `bronze/crops/extract_date=2026-10-01/crops.parquet` |
| `sensors` | `bronze/sensors/extract_date=2026-10-01/sensors.parquet` |
| `harvests` | `bronze/harvests/extract_date=2026-10-01/harvests.parquet` |

**Format.** Parquet, because the tables have fixed columns and types.

**Partitioning.** By the day the job ran for. `extract_date=2026-10-01` holds the rows whose
`updated_at` falls on 1 October in UTC. The job runs shortly after midnight, once that day is
over. A harvest logged as 50 kg on 1 October and corrected to 45 kg on 3 October appears in
both folders, once with each weight.

**The first run** has no earlier copy to build on, so it takes every existing row. If it has to
be run again, it takes every row again.

**Why only changes.** The cost follows what changed, not the size of the table. `harvests`
already has about 50,000 rows and keeps growing, while only a few of them change in a day.

**Running again.** The job gets the day as a parameter. By then Postgres may have overwritten
some of the versions the file holds, so the job does not start from nothing:

1. It reads the file that is already there, if there is one.
2. It reads the rows that Postgres has for that day now.
3. It puts both together and keeps one row for each `id` and `updated_at`.
4. It writes the result over the old file.

In the example above, a rerun of 1 October on 4 October finds nothing new in Postgres, because
the harvest now has the `updated_at` of 3 October. The 50 kg version is still in the file, so
it stays. Running the job many times gives the same result as running it once.

Replacing one file is a single step in an object store. If the job fails, the old file is still
there. Two runs for the same day must not happen at the same time, because one could overwrite
the result of the other.

**A limit.** Postgres keeps only the newest version of a row, so the lake can only keep versions
it has seen. If a row changes twice before it is copied, the first version is never seen. The
newest version is always copied.

**Left out.** `users` and `user_permissions` do not belong in the lake. They hold credentials
and access rules for the API, and the dashboards have their own users.

### Finance files

| File | Example path |
| --- | --- |
| Crop prices | `bronze/crop_prices/extract_date=2026-10-01/crop_prices.csv` |
| Grade multipliers | `bronze/grade_price_multipliers/extract_date=2026-10-01/grade_price_multipliers.csv` |
| Energy tariffs | `bronze/energy_tariffs/extract_date=2026-10-01/energy_tariffs.csv` |
| Water tariffs | `bronze/water_tariffs/extract_date=2026-10-01/water_tariffs.csv` |
| Operating costs | `bronze/operating_cost_rates/extract_date=2026-10-01/operating_cost_rates.csv` |

**Format.** The original CSV, unchanged. The finance team owns these files, so we do not control
their format, and the original lets us fix a parsing mistake. They are only a few
kilobytes, so Parquet would not make them noticeably faster to read.

**Partitioning.** By the day the job ran for, with the whole file in each folder. The files
have no `updated_at`, so we cannot tell which rows changed. We cannot partition by the month a
price applies to: each tariff file holds 96 months in one file, and the price files have no
date at all. The daily copy is the only record of when a price changed.

**Running again.** On the same day, the job writes the file again under the same name, which
replaces it. A copy from an earlier day is never replaced, because the source only has the
newest file, and writing it into an old day would hide the prices that were valid then.

## Silver

| Dataset | Example path | What changes from bronze |
| --- | --- | --- |
| Readings | `silver/readings/date=2026-10-01/` | duplicates and out of range values removed |
| Harvests | `silver/harvests/year=2026/` | one row per version, split by `harvested_at` |
| Other tables | `silver/farms/` | one row per version |
| Finance files | `silver/crop_prices/` | newest copy, as Parquet with correct types |

Everything in silver is Parquet.

- **Readings.** One file per day, built after 02:00 UTC on the next day, because readings
  arrive up to two hours late. When older readings arrive, the days they belong to are built
  again. Duplicates are found by `event_id`. A value outside `normal_min` and `normal_max` of
  its sensor type is treated as a fault and left out. Energy and water in the history cover a
  whole day instead of 10 minutes, so the range must be checked before it is applied to them.
- **Postgres tables.** The changes from all days are put together. Silver keeps each version
  once and still includes deleted rows. Working out the current state is the next module's job.
- **Harvests** are split by year because readers ask for a range of time. A month would hold
  too few rows to be worth a file.

**Running again.** The job replaces the whole partition folder, or the whole dataset if it has
no partitions. Replacing a folder is not one atomic step, so jobs that read silver start only
after the job that writes it has finished.

## Gold

| Question | Example path |
| --- | --- |
| What did the sensors report per farm, sensor type and day? | `gold/readings_daily/month=2026-10/` |
| How much revenue did each farm make per crop and month? | `gold/harvest_revenue_monthly/year=2026/` |

Gold is Parquet and is replaced the same way as silver. The partitions are larger than in
silver because the results are much smaller than the data they come from: at most 525 rows
a day for the readings.

Temperature, humidity, light, pH and CO2 are averaged over the day. Energy and water are added
up, because each reading is the amount used since the previous one. A reading carries only a
serial number, so its farm and sensor type come from `sensors`.

Revenue is `weight_kg` × `eur_per_kg` × grade `multiplier`. For example, 100 kg of Grade A
basil is 100 × 12.00 × 1.40 = 1,680 EUR.

Two things to know about revenue:

- The price files have no dates, so every harvest uses the newest price, old harvests
  included. Bronze keeps the daily copies, so this can be improved later.
- The ids in the finance files come from the old systems and may not match ours. Crops and
  grades should be matched by name.

## Assumptions

- The streaming job writes about every 10 minutes, and batch jobs run once a day. Neither is
  decided yet.
- The size of a day of readings is an estimate, not a measurement.
- Every change to a row also updates `updated_at`. A change made by hand in SQL that skips it
  would not reach the lake.
- "Every version of a row" means that we never delete a version we copied, not that we catch
  each change within a day.

## Decisions and alternatives

| Decision | We chose | We also considered | Why not |
| --- | --- | --- | --- |
| Buckets | One bucket, zones as prefixes | A bucket per zone | Simpler to give separate permissions, but more to set up. Permissions can also be set per prefix. |
| Zones | Describe all three now | Describe only bronze | Less guessing, but it hides where the data is going. A wrong plan for silver or gold is cheap, because both can be rebuilt from bronze. |
| Partition of readings | Day | Month | Every correction rewrites about 2.3 million rows. |
| | | Hour | About 3,150 rows per file and 8,760 folders a year. |
| | | Day and sensor | About 191,600 files a year with 144 rows each. |
| Format of readings | Parquet | JSON as sent | Several times larger, and a reader must read every field. |
| | | Parquet plus the original message | Stores everything twice. |
| Rerun of readings | Replace the folder of the batch | Replace the whole day | The job writes every 10 minutes and would have to reload the whole day each time. |
| | | Files named by Kafka offsets | Spark chooses its own file names. |
| | | Allow duplicates, clean them in silver | The pipeline would add to its output instead of replacing it. |
| Postgres rerun | Merge with the file that is there | Replace it with what Postgres has now | Loses versions that Postgres has overwritten. |
| | | A new folder for every run | A rerun would add to the output instead of replacing it. |
| | | Skip a day that succeeded | A wrong copy could not be fixed by running again. |
| Postgres copy | Only rows changed that day | Full table every day | The cost grows with the size of the table, not with what changed. |
| | | History tables or change data capture | Catches every change, but needs triggers on 11 tables or one more service to run. |
| Format of finance files | Original CSV | Parquet at once | A parsing mistake would leave us without the original. |
| Place of finance files | A copy every day | Overwrite one file | Old prices would be lost. |
| | | A copy only when a file changes | Needs extra code to notice a new file, and a second rule. |

No design here depends on renaming. In an object store a rename copies every object and deletes
the original. Spark's default way of finishing a write does rename files, so the next ticket
should set up a committer made for S3.
