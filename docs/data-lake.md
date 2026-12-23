# Data lake

This document describes how the data lake is laid out: its buckets, its zones, the path every object follows, and how each pipeline can run again without duplicating or losing data. It is the design only.

## Overview

The lake collects data from three sources: sensor readings from Kafka, operational tables from
Postgres, and price and tariff files from the finance team.

| Dataset | Format | One folder per | When the pipeline runs again |
|---|---|---|---|
| Sensor readings | Parquet | day the reading was taken | merges by `event_id`, no duplicates |
| Postgres tables | Parquet | month of the row's `updated_at` | merges by `id` and `updated_at` |
| Economics files | CSV, unchanged | day received, then version | same content keeps its version |

Each folder holds one file with a fixed name. All dates are in UTC.

## Buckets and zones

| Bucket | What it holds |
|---|---|
| `urban-green-raw` | Data as it was collected. All pipelines in this module write here. |
| `urban-green-curated` | Cleaned data. Reserved for the next module, which designs its layout. |
| `urban-green-state` | The streaming job's own state, such as checkpoints. |

In the raw zone we don't correct values or remove rows. If a later job has a bug, its output can be
rebuilt from raw.

`users` and `user_permissions` are not copied to the lake. They hold credentials and personal data,
and the dashboards have their own users, so no analysis needs them.

## Path naming convention

```text
s3://<bucket>/<domain>/<dataset>/<partition>=<YYYY-MM-DD>/<dataset>.<extension>
```

- Names are lowercase `snake_case`. Bucket names use hyphens.
- The partition name says which time it is: `recorded_date`, `sent_date`, `updated_month` or
  `received_date`.
- A month is written as its first day, so `updated_month=2026-10-01` means all of October. Spark
  then reads it as a date and not as text.
- Economics files have one more level, `version=<n>`, because finance can send two files in one day.

### Example paths

```text
s3://urban-green-raw/sensors/readings/recorded_date=2026-10-01/readings.parquet
s3://urban-green-raw/sensors/readings_rejected/sent_date=2026-10-01/readings_rejected.parquet

s3://urban-green-raw/operational/roles/updated_month=2026-10-01/roles.parquet
s3://urban-green-raw/operational/cities/updated_month=2026-10-01/cities.parquet
s3://urban-green-raw/operational/sensor_types/updated_month=2026-10-01/sensor_types.parquet
s3://urban-green-raw/operational/infrastructure_types/updated_month=2026-10-01/infrastructure_types.parquet
s3://urban-green-raw/operational/growing_system_types/updated_month=2026-10-01/growing_system_types.parquet
s3://urban-green-raw/operational/crop_categories/updated_month=2026-10-01/crop_categories.parquet
s3://urban-green-raw/operational/quality_grades/updated_month=2026-10-01/quality_grades.parquet
s3://urban-green-raw/operational/farms/updated_month=2026-10-01/farms.parquet
s3://urban-green-raw/operational/crops/updated_month=2026-10-01/crops.parquet
s3://urban-green-raw/operational/sensors/updated_month=2026-10-01/sensors.parquet
s3://urban-green-raw/operational/harvests/updated_month=2026-10-01/harvests.parquet

s3://urban-green-raw/economics/crop_prices/received_date=2026-10-01/version=1/crop_prices.csv
s3://urban-green-raw/economics/grade_price_multipliers/received_date=2026-10-01/version=1/grade_price_multipliers.csv
s3://urban-green-raw/economics/water_tariffs/received_date=2026-10-01/version=1/water_tariffs.csv
s3://urban-green-raw/economics/energy_tariffs/received_date=2026-10-01/version=1/energy_tariffs.csv
s3://urban-green-raw/economics/operating_cost_rates/received_date=2026-10-01/version=1/operating_cost_rates.csv
```

## Datasets

### Sensor readings

**Format: Parquet.** It stores each column separately, so a query reads only the columns it needs.
Next to the reading we store the original message text and its Kafka topic, partition, offset and
timestamp.

**Partition: the day of `recorded_at`.** We use the time a reading was taken, not the time it
arrived. If a farm loses its connection and a reading comes in late, it still belongs to the day it
was measured. The same goes for the history, which arrives years later.

**Why a day.** 525 sensors × 6 readings an hour × 24 hours = 75,600 readings a day.

| Partition | Estimated file size | Files per year |
|---|---|---|
| Hour | 0.2 MB | 8,760 |
| **Day** | **4.5 MB** | **365** |
| Month | 124 MB | 12 |

Hourly partitions would create too many small files, and each one has to be opened separately, which
slows reading down. A monthly file would be fine to read, but the stream rewrites the current file
about every 10 minutes, and a month is too much to rewrite each time.

A message that can't be parsed, or has no `recorded_at`, goes to `readings_rejected`, by the day it
was sent. It doesn't stop the stream and it isn't lost.

### Postgres tables

**Format: Parquet.** It keeps the column types, so decimals and timestamps stay exact.

**Partition: the month of `updated_at`.** The next module asks what changed in a period, and the
`updated_at` of a row version never changes, so each version has exactly one place. We use months
because the tables are small. The largest, `harvests`, has about 50,000 rows over several years, so
daily partitions would create thousands of files with about 20 rows each.

**Reading one day.** A reader filters on two columns: `updated_month`, so Spark opens only that
month's folder, and `updated_at`, to keep only the rows of that day. The folder always holds one
file, however often the job runs, because new rows are merged into it. For `harvests` that is about
600 rows a month today, so reading the whole file costs almost nothing. Rows are sorted by
`updated_at`, so if a file grows large, Parquet can skip the parts outside the requested day. If a
table reaches about 100 MB a month, we would move it to daily folders.

**Every version the job extracts is kept, deleted rows included.** Postgres only remembers the
current state, so a version that is replaced before the next run never reaches the lake. If a farm
goes from 10 to 12 growing beds on different days, the lake keeps both rows, so we can still
calculate the yield per bed for the time when it had 10.

### Economics files

**Format: the original CSV.** The files are only a few kilobytes, and if someone questions a price,
we can show exactly what finance sent.

**Partition: the day the file was received, then a version number.** Each file is complete, so jobs
read only the newest one: the latest date, and the highest version within it. If finance sends a
correction, even on the same day, it gets a new version and we keep both. The old one explains the
numbers in older reports. A file identical to the newest one isn't stored again.

## Running a pipeline again

For sensor readings and Postgres tables, the pipeline:

1. reads the file that is already in the folder, if there is one
2. adds the new rows, and replaces a row that has the same key
3. uploads the result under the same name, which replaces the old file in one step

Running it once or five times gives the same result.

**The job writes the file itself.** Spark chooses its own file names, so its built-in writer can't
replace a file under a fixed name. For every batch, Spark reads the new messages from Kafka and passes
them to our own code (`foreachBatch`). For each day in the batch, that code reads the day's file,
merges the new readings by `event_id`, and uploads the result as one object named `readings.parquet`.
A full day is 75,600 rows, about 4.5 MB, so it fits in memory. The Postgres job writes its files the
same way.

- **Sensor readings:** the key is `event_id`, which is the same every time a reading is sent. The job
  saves its position in Kafka only after the upload. If it fails before that, it reads the same
  messages again and finds that they are already there. Kafka offsets wouldn't work as the key,
  because a recreated topic sends the history again with new offsets. Rejected messages may have no
  `event_id`, so they use the Kafka topic, partition, offset and timestamp.
- **Postgres tables:** the key is `id` and `updated_at`. The period is a parameter of the run. Each
  run also covers the day before, so changes made after the last run aren't missed.
- **Economics files:** the received date is a parameter. The job compares the file's checksum with the
  versions already stored for that date. The same content keeps its version, new content gets the next.

**Why we don't delete the old file and write a new one.** Say a farm changes on 5 October and again
on 20 October. If the job for October runs again, Postgres returns only the version from the 20th.
Overwriting the file would lose the first version for good. Because the job merges, a rerun never
removes a version the file already holds, even if Postgres no longer has it. A day that already
succeeded can be run again safely.

Only one job writes to a dataset at a time, because two jobs could overwrite each other's changes.

## Decisions and alternatives

| Decision | Rejected | Why |
|---|---|---|
| Merge into one file per partition | Add a new file for every batch | At least 144 small files a day, and a repeated batch would add duplicates |
| Merge into one file per partition | Spark's dynamic partition overwrite | It replaces the whole partition, so older row versions would be lost. It also relies on renames, which are slow on object storage |
| Plain Parquet files | Delta Lake or Iceberg | They add transactions and merges, but our files are small and have one writer. Worth reconsidering if that changes |
| Copy only changed rows | A full copy of every table each day | It stores the same rows every day, and running an old day again would save today's state under the old date |
| One date in the path | `year=/month=/day=` | A range of dates would need a complicated filter on three columns |
| Partition by time only | Also by farm | The files would be about 0.06 MB, and a reading doesn't say which farm it is from |
| Copy changed rows once a day | Change data capture (CDC) | It catches every change, but it is one more service to run for tables that rarely change |

## Known limits

- If a row changes twice between two runs, only the last version reaches the lake. We read "every
  version" as every version a batch job sees, because Postgres keeps no history of its own. Running
  the job more often narrows the gap. Capturing every change would need CDC or a history table in
  Postgres.
- If a run changes several files and fails halfway, some are new and some are old until it runs
  again.
- The history has one reading per sensor per day, so it becomes about 2,500 small files of 525 rows.
  We accept this to keep one layout for all readings. It is loaded in large batches, and the curated
  zone can combine these files.