# Data lake

We keep everything the platform collects in MinIO. It has no tables or real folders, only file
names, so all pipelines and readers need to stick to the layout below.

## Buckets and zones

| Bucket | Zone | Contents |
| --- | --- | --- |
| `urban-green-raw` | Raw | Data as received. Everything else can be rebuilt from it. |
| `urban-green-clean` | Clean | Deduplicated, typed data built only from raw. |

For now we only clean the sensor readings, since they can contain duplicates. Postgres data
already has proper types and the finance files are small and rarely change.

```mermaid
flowchart LR
    kafka[Kafka readings] --> raw[(urban-green-raw)]
    postgres[Postgres tables] --> raw
    economics[Economics files] --> raw
    raw -->|readings only| clean[(urban-green-clean)]
```

## Naming convention

`<bucket>/<source>/<dataset>/<partition>=<value>/<file>`

- Sources are `kafka`, `postgres` and `economics`.
- Names are lowercase and use `snake_case`.
- Spark reads `name=value` folders as columns.
- Dates are `YYYY-MM-DD` and months are `YYYY-MM`, both in UTC.
- Dates come from the data or the run's parameter, not from the writer's clock.

## Datasets

| Dataset | Example path | Format |
| --- | --- | --- |
| Readings, raw | `urban-green-raw/kafka/sensor_readings/date=2026-10-01/partition-0_offset-000000120000.jsonl` | JSON Lines |
| Readings, clean | `urban-green-clean/kafka/sensor_readings/month=2026-10/data.parquet` | Parquet |
| cities | `urban-green-raw/postgres/cities/extracted_date=2026-10-01/data.parquet` | Parquet |
| infrastructure_types | `urban-green-raw/postgres/infrastructure_types/extracted_date=2026-10-01/data.parquet` | Parquet |
| growing_system_types | `urban-green-raw/postgres/growing_system_types/extracted_date=2026-10-01/data.parquet` | Parquet |
| crop_categories | `urban-green-raw/postgres/crop_categories/extracted_date=2026-10-01/data.parquet` | Parquet |
| sensor_types | `urban-green-raw/postgres/sensor_types/extracted_date=2026-10-01/data.parquet` | Parquet |
| quality_grades | `urban-green-raw/postgres/quality_grades/extracted_date=2026-10-01/data.parquet` | Parquet |
| roles | `urban-green-raw/postgres/roles/extracted_date=2026-10-01/data.parquet` | Parquet |
| farms | `urban-green-raw/postgres/farms/extracted_date=2026-10-01/data.parquet` | Parquet |
| crops | `urban-green-raw/postgres/crops/extracted_date=2026-10-01/data.parquet` | Parquet |
| sensors | `urban-green-raw/postgres/sensors/extracted_date=2026-10-01/data.parquet` | Parquet |
| harvests | `urban-green-raw/postgres/harvests/extracted_date=2026-10-01/data.parquet` | Parquet |
| users | `urban-green-raw/postgres/users/extracted_date=2026-10-01/data.parquet` | Parquet |
| user_permissions | `urban-green-raw/postgres/user_permissions/extracted_date=2026-10-01/data.parquet` | Parquet |
| crop_prices | `urban-green-raw/economics/crop_prices/ingest_date=2026-10-01/crop_prices.csv` | CSV |
| grade_price_multipliers | `urban-green-raw/economics/grade_price_multipliers/ingest_date=2026-10-01/grade_price_multipliers.csv` | CSV |
| energy_tariffs | `urban-green-raw/economics/energy_tariffs/ingest_date=2026-10-01/energy_tariffs.csv` | CSV |
| water_tariffs | `urban-green-raw/economics/water_tariffs/ingest_date=2026-10-01/water_tariffs.csv` | CSV |
| operating_cost_rates | `urban-green-raw/economics/operating_cost_rates/ingest_date=2026-10-01/operating_cost_rates.csv` | CSV |

## Sensor readings

Raw files keep every Kafka message as one line of JSON. Clean files use Parquet because it's
compressed and a query can read just the columns it needs.

We partition by `recorded_at`, the time the reading was taken. Kafka's timestamp is the time
it was sent, which would put late readings and the history in the wrong period.

About 525 sensors report every 10 minutes: 75,600 readings, roughly 10 MB of JSON, per day.
The history only has one reading per sensor per day.

Raw has one folder per day, so we can check or reprocess a single day. The history makes lots
of small files there, but they're only read to build the clean data. Clean has one file per
month to avoid thousands of tiny ones, with rows sorted by `recorded_at`. We don't partition
by sensor or farm: it would mean many more files and most queries ask for a time range.

### Running again

- Before writing raw files, the writer saves the Kafka offset range of the batch. A retry uses
  the same range and file names (date, Kafka partition, first offset), so it overwrites them.
- The clean job takes a month, reads its raw days, keeps one row per `event_id` and overwrites
  `data.parquet`. Overwriting one object is atomic, so no rename is needed.
- Readings can be up to two hours late, so the daily job runs after 02:00 UTC and rebuilds the
  month that yesterday belongs to.
- Once the history is in raw, we run the clean job once for each month.

## Postgres tables

We store the extracts as Parquet, which keeps column types such as exact decimals for weights.

The extract for day D takes rows with `updated_at` within that day. The first one also takes
everything older. It goes into `extracted_date=D`. We don't partition by the date of
`updated_at`, because old harvests would create thousands of tiny folders.

We keep every extracted version of a row, including soft-deleted ones. If a row changes twice
between extracts, we only get the latest state. `users.password_hash` is left out because
analysis doesn't need it.

Postgres only holds the latest version of a row, so extracting an old day again could miss
rows that changed since. A rerun therefore combines the new rows with the existing file, keeps
one row per `id` and `updated_at` and overwrites `data.parquet`.

## Economics files

The finance files stay as CSV, exactly as we received them. They go into a folder for the day
we loaded them (`ingest_date`), so old prices aren't lost when finance changes them. Readers
use the newest folder. Running again on the same day overwrites the same file.

## Who reads the data

| Data | Reader | How it reads |
| --- | --- | --- |
| Readings, raw | Clean job | All days of one month |
| Readings, clean | Warehouse and analytical jobs | By time range: the months needed, then `recorded_at` |
| Postgres extracts | Warehouse | New `extracted_date` folders, then the latest row per `id` |
| Economics files | Warehouse | The newest `ingest_date` folder |

## Alternatives considered

| Alternative | Why not |
| --- | --- |
| One bucket with a folder per zone | Two buckets can have their own access and retention rules. |
| A third zone with aggregates | The warehouse in the next module will do that. |
| `year=/month=/day=` folders | One date value is easier to filter by range. |
| Hourly partitions | About 3,000 readings per file is too small. |
| Full copy of every table each day | It stores unchanged rows again and again. |
| Adding new files on a rerun | It creates duplicates. |

## Limitations

- A row changed several times between extracts keeps only its latest state.
- A change committed after its day was extracted can be missed.
- If a Postgres extract file is lost, older row versions can't be read from Postgres again.
- Readings more than two hours late appear in clean only when their month is rebuilt.
