# Data lake design

The lake is the object storage where everything the platform collects lands in raw form.
This document fixes its layout. Changing it later means moving data and rewriting readers.

## Zones and buckets

- `urban-green-raw`: data as it arrived. Never cleaned or corrected.
- `urban-green-clean`: deduplicated and typed Parquet, built from raw. Nothing writes to it
  in this module.

## Path convention

`s3://urban-green-<zone>/<source>/<dataset>/<key>=<value>/<file>`

- Lowercase `snake_case`. Table and file names match their source.
- Partitions use `name=value`, so Spark discovers them without configuration.
- Dates are `YYYY-MM-DD` in UTC.
- Nothing relies on renaming: in object storage a rename is a copy and a delete.

## Who reads what

| Dataset | Reader | How it reads |
| --- | --- | --- |
| Sensor readings | Clean-zone and warehouse jobs | A range of `recorded_date` |
| Postgres tables | Clean-zone and warehouse jobs | All versions, to work out state at a point in time |
| Economics files | Warehouse jobs | All deliveries, then pick the one that applies |

## Datasets and example paths

File names of Parquet parts are illustrative; Spark generates its own.

All paths are under `s3://urban-green-raw/`. The example period is 2026-10-01.

| Dataset | Example path |
| --- | --- |
| Sensor readings | `sensors/readings/recorded_date=2026-10-01/batch_id=42/part-00000.parquet` |
| quality_grades | `postgres/quality_grades/extract_date=2026-10-01/part-00000.parquet` |
| sensor_types | `postgres/sensor_types/extract_date=2026-10-01/part-00000.parquet` |
| infrastructure_types | `postgres/infrastructure_types/extract_date=2026-10-01/part-00000.parquet` |
| growing_system_types | `postgres/growing_system_types/extract_date=2026-10-01/part-00000.parquet` |
| crop_categories | `postgres/crop_categories/extract_date=2026-10-01/part-00000.parquet` |
| cities | `postgres/cities/extract_date=2026-10-01/part-00000.parquet` |
| farms | `postgres/farms/extract_date=2026-10-01/part-00000.parquet` |
| crops | `postgres/crops/extract_date=2026-10-01/part-00000.parquet` |
| sensors | `postgres/sensors/extract_date=2026-10-01/part-00000.parquet` |
| harvests | `postgres/harvests/extract_date=2026-10-01/part-00000.parquet` |
| roles | `postgres/roles/extract_date=2026-10-01/part-00000.parquet` |
| Crop prices | `economics/crop_prices/extract_date=2026-10-01/crop_prices.csv` |
| Grade price multipliers | `economics/grade_price_multipliers/extract_date=2026-10-01/grade_price_multipliers.csv` |
| Energy tariffs | `economics/energy_tariffs/extract_date=2026-10-01/energy_tariffs.csv` |
| Water tariffs | `economics/water_tariffs/extract_date=2026-10-01/water_tariffs.csv` |
| Operating cost rates | `economics/operating_cost_rates/extract_date=2026-10-01/operating_cost_rates.csv` |

The clean zone follows the same convention, for example
`s3://urban-green-clean/sensors/readings/recorded_date=2026-10-01/part-00000.parquet`.

The `users` and `user_permissions` tables are excluded from the Data Lake because they contain application credentials and access-control information that is not needed for analytical workloads. Dashboards manage their own users.

## File formats

| Dataset | Raw format | Why |
| --- | --- | --- |
| Sensor readings | Parquet, original payload kept in a column | Message stays untouched, time-range reads are cheap |
| Postgres tables | Parquet | Preserves column types; there is no source file to copy |
| Economics files | CSV, byte for byte | Already files; tiny, so a columnar format gains nothing |

`payload` is `binary`: the Kafka message value exactly as received, never cast or
re-serialized.

Each sensor reading is a JSON Kafka message with four fields: `event_id`, `serial_number`, `recorded_at` and `value`. The Kafka message key is `serial_number`, which keeps readings from the same sensor ordered in one partition. `recorded_at` is the reading time in UTC, expressed as Unix epoch seconds. Kafka's message timestamp represents the send time and must not be used to determine the reading date.

The message does not contain a farm ID, sensor ID, unit or sensor type. These attributes
must be resolved from the operational data using `serial_number`.

A message with a missing, invalid or unusable `recorded_at` cannot be assigned to a
`recorded_date` partition. Such messages are stored under
`sensors/quarantine/ingestion_date=YYYY-MM-DD/`, preserving the original message and
recording the rejection reason. They are excluded from the clean zone until they can be
corrected or investigated.

## Partitioning

**Sensor readings: `recorded_date`**, the UTC date of `recorded_at`, not of arrival.
A late reading and years-old history both land in the day they were taken, and time-range
queries skip other days.

About 525 sensors reporting every 10 minutes give 75,600 readings a day, roughly 1.5 MB of
Parquet at an estimated 20 bytes per reading (more with the payload). Hourly partitions
would give files around 63 KB. Monthly ones would make any rebuild rewrite a whole month.
Daily files are still small, which we accept.

Streaming writes many small files in raw. They are merged into one file per day when the
clean zone is built.

**Postgres tables: `extract_date`**, the day whose changes (`updated_at` within that UTC
day) the partition holds. The first load, for date D, takes **every existing row** with
`updated_at` before the end of D. Each later run takes one UTC day. A missed day is run
with its own date. Why: one run owns one partition, so a rerun replaces it without touching
other days.

**Economics files: `extract_date`**, the delivery date, so a new delivery does not erase an
older price list.

## How Spark reads the lake

Spark reads all files under the path it is given and turns `name=value` folders into columns.
A filter on `recorded_date` skips the other folders (partition pruning). Many small files add
overhead, because each one has to be listed and opened.

## Reruns

The period is always a parameter of the run, never "today".

- **Economics files:** the same delivery writes the same key and overwrites it.
- **Postgres tables:** the run reads the existing partition, adds the new extract and deduplicates on `(id, updated_at)`. A plain overwrite would lose versions that the database no longer has. Since Spark must not overwrite a path it is still reading, the merged result is first written to a temporary prefix. After the write succeeds, the files are copied from the temporary prefix to the final partition path, and the temporary files are deleted. The final partition is therefore replaced only after the merged result has been successfully written.
- **Sensor readings:** each micro-batch owns `recorded_date=*/batch_id=N/` and overwrites it
  on retry (`foreachBatch` with dynamic partition overwrite). The checkpoint must be
  persisted: if it is lost, batch ids restart and would overwrite older data.
  `batch_id` is a folder, not part of the file name, because Spark chooses file names itself
  and can only overwrite a whole partition. It adds no extra files: a micro-batch writes
  separate files for each date either way.
- **Clean zone:** rebuild the affected date from raw and overwrite it.

## Known limitations

- A row changed twice between two extracts keeps only its latest version.
- Kafka retention limits how far back readings can be replayed. After that, raw is the only
  copy.
- Loading years of history creates many small files in raw.

## Decisions and alternatives

| Decision | Alternative | Why not |
| --- | --- | --- |
| One bucket per zone | One bucket with zone prefixes | Access and retention rules are simpler per bucket |
| Two zones | A third, curated zone | The warehouse in the next module fills that role |
| Readings by day | By hour, month or sensor | Too many tiny files, or too much to rewrite |
| Readings as Parquet | Gzipped JSON | Every read would parse text |
| `harvests` by `extract_date` | By `harvested_at` | New versions of old rows would rewrite old partitions |
| Compact in clean | Compact in raw | Raw stays as written |
