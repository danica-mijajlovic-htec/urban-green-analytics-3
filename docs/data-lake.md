# Data lake

We keep everything the platform collects in MinIO. It has no tables or real folders, only file
names, so all pipelines and readers need to stick to the layout below.

## Buckets and zones

Everything goes into one bucket, `urban-green-raw`, holding data as we received it. We don't
add a clean zone yet, because nothing in this module would build it.

```mermaid
flowchart LR
    kafka[Kafka readings] -->|streaming job| raw[(urban-green-raw)]
    postgres[Postgres tables] -->|batch job| raw
    economics[Economics files] -->|batch job| raw
```

## Naming convention

`<bucket>/<source>/<dataset>/<partition>=<value>/.../<file>`

- Sources are `kafka`, `postgres` and `economics`.
- Names are lowercase and use `snake_case`.
- Spark reads `name=value` folders as columns.
- Dates are `YYYY-MM-DD`, in UTC.
- Dates come from the data or the run's parameter, not from the writer's clock.
- Jobs replace whole folders. Spark picks its own file names, so nothing depends on them.

## Datasets

| Dataset | Example path | Format |
| --- | --- | --- |
| Sensor readings | `urban-green-raw/kafka/sensor_readings/date=2026-10-01/batch_id=42/` | Parquet |
| Rejected messages | `urban-green-raw/kafka/sensor_readings_rejected/sent_date=2026-10-01/batch_id=42/` | Parquet |
| cities | `urban-green-raw/postgres/cities/extracted_date=2026-10-01/` | Parquet |
| infrastructure_types | `urban-green-raw/postgres/infrastructure_types/extracted_date=2026-10-01/` | Parquet |
| growing_system_types | `urban-green-raw/postgres/growing_system_types/extracted_date=2026-10-01/` | Parquet |
| crop_categories | `urban-green-raw/postgres/crop_categories/extracted_date=2026-10-01/` | Parquet |
| sensor_types | `urban-green-raw/postgres/sensor_types/extracted_date=2026-10-01/` | Parquet |
| quality_grades | `urban-green-raw/postgres/quality_grades/extracted_date=2026-10-01/` | Parquet |
| roles | `urban-green-raw/postgres/roles/extracted_date=2026-10-01/` | Parquet |
| farms | `urban-green-raw/postgres/farms/extracted_date=2026-10-01/` | Parquet |
| crops | `urban-green-raw/postgres/crops/extracted_date=2026-10-01/` | Parquet |
| sensors | `urban-green-raw/postgres/sensors/extracted_date=2026-10-01/` | Parquet |
| harvests | `urban-green-raw/postgres/harvests/extracted_date=2026-10-01/` | Parquet |
| crop_prices | `urban-green-raw/economics/crop_prices/ingest_date=2026-10-01/crop_prices.csv` | CSV |
| grade_price_multipliers | `urban-green-raw/economics/grade_price_multipliers/ingest_date=2026-10-01/grade_price_multipliers.csv` | CSV |
| energy_tariffs | `urban-green-raw/economics/energy_tariffs/ingest_date=2026-10-01/energy_tariffs.csv` | CSV |
| water_tariffs | `urban-green-raw/economics/water_tariffs/ingest_date=2026-10-01/water_tariffs.csv` | CSV |
| operating_cost_rates | `urban-green-raw/economics/operating_cost_rates/ingest_date=2026-10-01/operating_cost_rates.csv` | CSV |

The `users` and `user_permissions` tables stay out of the lake. They hold credentials and
access rights and dashboards have their own users.

## Sensor readings

### Format

The streaming job writes Parquet, so readers don't have to parse text. Each row has the
reading's fields and a `payload` column with the original message.

### Partitioning

We partition by the month of `recorded_at`, the time the reading was taken. Kafka's timestamp
is the send time, which would put late readings and the history in the wrong period.

About 525 sensors report every 10 minutes: 75,600 readings, roughly 10 MB of JSON, per day.
The history only has one reading per sensor per day, so it becomes thousands of small files.
We accept that, so a reader of one day doesn't have to read a whole month. We don't partition
by sensor or farm, since most queries ask for a time range.

### Reading a range of time

A reader builds the `date=` paths for the days it needs and passes them to Spark, with
`basePath` set to `urban-green-raw/kafka/sensor_readings/`. Spark then lists and opens only
those folders, and `date` and `batch_id` remain columns.

### Reruns

The job runs once an hour and Spark numbers each batch. It writes each batch with
`partitionBy("date", "batch_id")` and dynamic partition overwrite. A retried batch has the
same number and data, so it replaces its own folders. The job keeps its checkpoint between
runs, which is where Spark tracks the batch numbers.

Late readings simply arrive in a later batch, in the folder of the day they were taken.
The same reading sent twice can appear twice, so readers keep one row per `event_id`.

### Rejected messages

A message that isn't valid JSON, or has no usable `recorded_at`, goes to
`sensor_readings_rejected`, and the job carries on. We store its original bytes, Kafka topic,
partition, offset, timestamp and the reason, in Parquet so the bytes are kept unchanged. These
are partitioned by the date it was sent, since they may have no usable `recorded_at`, and are
replaced on a retry in the same way.

## Postgres tables

We store the extracts as Parquet, which keeps column types such as exact decimals for weights.

The extract for day D takes rows with `updated_at` within that day. The first one also takes
everything older. It goes into `extracted_date=D`, so each run has its own folder to replace.
We don't partition by the date of `updated_at`, because old harvests would create thousands of
tiny folders.

We keep every extracted version of a row, including soft-deleted ones.

Postgres only holds the latest version of a row, so extracting an old day again could miss
rows that changed since. A rerun therefore combines the new rows with the existing ones, keeps
one row per `id` and `updated_at` and replaces the `extracted_date` folder.

## Economics files

The finance files stay as CSV, exactly as we received them. They go into a folder for the day
we loaded them (`ingest_date`), so old prices aren't lost when finance changes them. Readers
use the newest folder. Running again on the same day replaces that folder.

## Who reads the data

| Data | Reader | How it reads |
| --- | --- | --- |
| Sensor readings | Warehouse and analytical jobs | Only the `date=` folders in the range |
| Rejected messages | The team, when something is wrong | By send date |
| Postgres extracts | Warehouse | New folders, then the latest row per `id` |
| Economics files | Warehouse | The newest `ingest_date` folder |

## Alternatives considered

| Alternative | Why not |
| --- | --- |
| JSON Lines in raw, Parquet in a clean zone | Readers would parse text until a clean job exists. |
| Monthly reading partitions | Reading one day would open every file of the month. |
| Files named after Kafka offsets | Spark chooses file names itself. |
| `year=/month=/day=` folders | A single value is simpler to filter by range. |
| Full copy of every table each day | It stores unchanged rows again and again. |

## Limitations

- Hourly batches create many small files. Merging them can be added later.
- If the streaming checkpoint is lost, batch numbers restart and could overwrite old folders.
- Dynamic overwrite may rename files, which means copying them in object storage.
- A row changed several times between extracts keeps only its latest state.
- A change committed after its day was extracted can be missed.
