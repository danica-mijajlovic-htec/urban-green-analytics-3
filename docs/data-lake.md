# Data lake layout

The data lake is where everything the platform collects lands before anyone analyzes it.
This document says where each dataset goes, in which format, how it is partitioned, and how
a pipeline that runs twice avoids writing the same data twice.

This is the design only. The lake itself is built in the next ticket.

## Overview

| Source | Pipeline | Datasets | Lands |
| --- | --- | --- | --- |
| Sensors, through Kafka | streaming | 1 | all the time |
| Postgres | batch | 13 tables | once a day |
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
s3://urban-green-lake/<zone>/<dataset>/<partition>=<value>/<file>
```

- Names are lower case with underscores. Keys are case sensitive, so `Readings/` and
  `readings/` would be two different places.
- A table from Postgres keeps its table name. A finance file keeps its file name.
- Partition folders use `name=value`, which Spark recognizes as a column by itself.
- Dates are written `YYYY-MM-DD`, months `YYYY-MM`. All of them are in UTC, so every day has
  24 hours and does not depend on daylight saving time.
- A dataset too small to split has no partition folder.

The name of the partition says which time it means:

| Partition | Meaning |
| --- | --- |
| `date` | the day a reading was taken |
| `sent_date` | the day Kafka says a message was sent |
| `extract_date` | the day a batch job copied the data |
| `month`, `year` | the period the rows describe |

## Bronze

### Sensor readings

```text
bronze/readings/date=2026-10-01/part-0-45000-45524.parquet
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

**Running again.** The file name holds the Kafka partition and the first and last offset of
the batch. If the job fails after writing and handles the same messages again, it produces
the same name and overwrites the same file. This only works if a restarted job takes exactly
the same range of offsets, so the job must save the range before it writes. It also needs the
messages to still be in Kafka, which by default removes them after a week.

**The cost.** If the job writes every 10 minutes, it makes at least 144 small files a day, and
more if the topic has several partitions. Bronze accepts this. Readers who want a range of
time should use silver, which has one file per day.

### Rejected readings

```text
bronze/readings_rejected/sent_date=2026-10-01/part-0-45000-45524.parquet
```

A message that does not fit the schema, such as text where a number should be, goes here so
that nothing is lost. The original message is kept as text in one column. These messages may
have no usable `recorded_at`, so this is the one place where we partition by the time Kafka
recorded. The file name follows the same rule as above.

A value that is wrong but has the right type, like 999, is not rejected. It stays in
`readings`.

### Postgres tables

Every table is copied in full once a day, as one Parquet file. Rows with `is_deleted` set
are copied too.

| Table | Example path |
| --- | --- |
| `roles` | `bronze/roles/extract_date=2026-10-01/part-0.parquet` |
| `quality_grades` | `bronze/quality_grades/extract_date=2026-10-01/part-0.parquet` |
| `sensor_types` | `bronze/sensor_types/extract_date=2026-10-01/part-0.parquet` |
| `infrastructure_types` | `bronze/infrastructure_types/extract_date=2026-10-01/part-0.parquet` |
| `growing_system_types` | `bronze/growing_system_types/extract_date=2026-10-01/part-0.parquet` |
| `crop_categories` | `bronze/crop_categories/extract_date=2026-10-01/part-0.parquet` |
| `cities` | `bronze/cities/extract_date=2026-10-01/part-0.parquet` |
| `farms` | `bronze/farms/extract_date=2026-10-01/part-0.parquet` |
| `crops` | `bronze/crops/extract_date=2026-10-01/part-0.parquet` |
| `sensors` | `bronze/sensors/extract_date=2026-10-01/part-0.parquet` |
| `harvests` | `bronze/harvests/extract_date=2026-10-01/part-0.parquet` |
| `users` | `bronze/users/extract_date=2026-10-01/part-0.parquet` |
| `user_permissions` | `bronze/user_permissions/extract_date=2026-10-01/part-0.parquet` |

**Format.** Parquet, because the tables have fixed columns and types.

**Partitioning.** By the day of the copy. Each folder is a full picture of the table on that
day, so the lake keeps old versions of a row that Postgres has already overwritten. A harvest
logged as 50 kg on 1 October and corrected to 45 kg on 3 October appears with both weights.

**Why the full table.** All 13 tables together have about 51,000 rows, and about 50,000 of
them are in `harvests`. Copying only changed rows would save little space and could lose a
version when a job runs again later.

**Running again.** The file name is always `part-0.parquet`, so a second run on the same day
overwrites the first. We never rerun a past day, because Postgres no longer knows what the
tables looked like then. A missed day stays missing.

**A limit.** Every version we copy stays in the lake, and deletes are visible because they only
set `is_deleted`. If a row changes twice between two copies, though, only the last version is
copied.

**Personal data.** `password_hash`, `email` and `full_name` are left out of `users`. No
analysis we plan needs them, and daily copies would make them hard to delete. A column is
easy to add later.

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

**Partitioning.** By the day of the copy, the same rule as for Postgres. We cannot partition
by the month a price applies to: each tariff file holds 96 months in one file, and the price
files have no date at all. The daily copy is the only record of when a price changed.

**Running again.** The file name is fixed, so a second run on the same day overwrites the
first.

## Silver

| Dataset | Example path | What changes from bronze |
| --- | --- | --- |
| Readings | `silver/readings/date=2026-10-01/part-0.parquet` | duplicates and out of range values removed |
| Harvests | `silver/harvests/year=2026/part-0.parquet` | one row per version, split by `harvested_at` |
| Other tables | `silver/farms/part-0.parquet` | one row per version |
| Finance files | `silver/crop_prices/part-0.parquet` | newest copy, as Parquet with correct types |

Everything in silver is Parquet.

- **Readings.** One file per day, built after 02:00 UTC on the next day, because readings
  arrive up to two hours late. When older readings arrive, the days they belong to are built
  again. Duplicates are found by `event_id`. A value outside `normal_min` and `normal_max` of
  its sensor type is treated as a fault and left out. Energy and water in the history cover a
  whole day instead of 10 minutes, so the range must be checked before it is applied to them.
- **Postgres tables.** The daily copies repeat every row that did not change. Silver keeps
  each version once and still includes deleted rows. Working out the current state is the
  next module's job.
- **Harvests** are split by year because readers ask for a range of time. A month would hold
  too few rows to be worth a file.

**Running again.** Each partition is one file with a fixed name. Writing it again replaces it
in a single step, so a reader sees the old version or the new one, never half of each.

## Gold

| Question | Example path |
| --- | --- |
| What did the sensors report per farm, sensor type and day? | `gold/readings_daily/month=2026-10/part-0.parquet` |
| How much revenue did each farm make per crop and month? | `gold/harvest_revenue_monthly/year=2026/part-0.parquet` |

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
| Rerun of readings | File named by offsets | Replace the whole day | The job writes every 10 minutes and would have to reload the whole day each time. |
| | | Allow duplicates, clean them in silver | The pipeline would add to its output instead of replacing it. |
| Postgres copy | Full table every day | Only changed rows | A later rerun can lose a version of a row. |
| | | History tables or change data capture | Catches every change, but needs triggers on 13 tables or one more service to run. |
| Format of finance files | Original CSV | Parquet at once | A parsing mistake would leave us without the original. |
| Place of finance files | A copy every day | Overwrite one file | Old prices would be lost. |
| | | A copy only when a file changes | Needs extra code to notice a new file, and a second rule. |

No pipeline renames files to publish its output. In an object store a rename copies every
object and deletes the original, so each job writes straight to the final path.
