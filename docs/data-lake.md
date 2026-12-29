# Data lake layout

## Overview

The data lake is the landing area for data used by the analytical part of the
Urban Green Analytics Platform. It uses MinIO as S3-compatible object storage.

Module 2 lands sensor readings from Kafka through Spark Structured Streaming,
operational data from PostgreSQL through scheduled incremental extraction, and
the economics CSV files through batch ingestion. Module 3 reads the lake with
Spark to populate the ClickHouse warehouse.

This document defines the layout, formats, partitioning and reprocessing
contracts. Deployment and pipeline implementation are outside this ticket.

## Buckets and zones

| Bucket | Purpose |
| --- | --- |
| `urban-green-lake` | Raw business datasets and quarantined sensor messages |
| `urban-green-control` | Streaming checkpoints, extraction watermarks and temporary output |

The data bucket has two logical areas:

- `raw/`: source data, preserving original business values, identifiers and
  captured history. Encoding source records as Parquet is a physical format
  change, not a business transformation.
- `quarantine/`: sensor messages that cannot be parsed or assigned to a valid
  event-time partition, including conflicting event identifiers.

The raw area serves the purpose of the Bronze layer in a
Medallion architecture.
Silver and Gold lake zones are not introduced in Module 2: cleaning, enrichment
and analytical modeling are performed by Module 3 and delivered to ClickHouse.
Additional lake zones can be introduced when there is a concrete need.

Technical state and incomplete output are kept in a separate bucket so they
cannot be mistaken for business data by analytical readers. Both buckets are
private. Writers own only their assigned dataset prefixes and technical state;
analytical jobs read published data directly from the data bucket.

## Naming conventions

Business data uses the following key structure:

```text
s3://<bucket>/<area>/<source>/<dataset>/<partition-key=value>/<file>
```

The partition segment is omitted for unpartitioned datasets.

- Bucket names use lowercase letters and hyphens.
- Source, dataset and partition column names use lowercase snake_case.
- PostgreSQL dataset names match source table names.
- Dates use `YYYY-MM-DD`; months use `YYYY-MM`.
- Timestamp-derived partition dates and months are calculated in UTC.
- File extensions identify the storage format.
- Dataset readers start at the dataset root or specify its base path when
  selecting partitions directly.

Object keys are case-sensitive, and slashes represent logical prefixes rather
than physical folders.
The `name=value` convention lets Spark discover partition columns
automatically.
No pipeline depends on a cheap directory rename.

## Sensor readings

### Format and schema

Sensor readings are stored in Snappy-compressed Parquet. Parquet preserves
structured types, supports column pruning and compression, and lets future
readers avoid repeatedly parsing JSON.

The simulator publishes JSON messages with
these fields:

| Column | Type | Meaning |
| --- | --- | --- |
| `event_id` | String | Deterministic identifier of a reading |
| `serial_number` | String | Sensor serial number |
| `recorded_at` | Int64 | Measurement time in UTC epoch seconds |
| `value` | Double | Reported measurement |

The lake also retains the original message value as binary `payload`, the
`kafka_timestamp` as a UTC timestamp, the source `topic` as a string,
`partition` as an integer and `offset` as Int64. These fields preserve the
original message and its provenance.

The simulator sends no farm ID, sensor type or unit. Such information is joined
from operational data in Module 3. Out-of-range numeric measurements remain in
raw storage; business validation belongs to the transformation layer.

### Volume and partitioning

There are 525 sensors reporting every 10 minutes:

| Period | Expected live readings |
| --- | ---: |
| Hour | 3,150 |
| Day (525 x 144) | 75,600 |
| 30-day month | 2,268,000 |
| 365-day year | 27,594,000 |

The initial backfill contains approximately 1.3 million readings, with one
reading per sensor per historical day rather than one every 10 minutes.

At an illustrative 120 bytes per JSON message, a live day contains about 9.1 MB
of payload and a historical day about 63 KB. These are estimates before
compression and additional metadata, not measured Parquet sizes.

The required growth from 75 to 200 farms, with 50% more data per farm, gives
an estimated fourfold increase to 302,400 live readings per day.

The dataset is partitioned by the UTC calendar date derived from `recorded_at`:

```text
raw/kafka/sensor_readings/recorded_date=2026-10-01/readings.parquet
```

A reading taken on October 1 and sent on October 2 belongs to October 1.
Historical readings belong to their original measurement dates. Kafka message
time is retained for provenance but does not determine the raw partition.

The following alternatives were considered:

| Layout | Partitions/year | Live readings/partition | Trade-off |
| --- | ---: | ---: | --- |
| Monthly | 12 | About 2,268,000 | Fewer objects, but a day query reads a monthly partition |
| Daily | 365 | 75,600 | Supports daily and time-range analytical reads |
| Daily and hourly | 8,760 | 3,150 | More small partitions and object requests |
| Daily and farm | 27,375 | About 1,008 | Too fine for the current workload |
| Daily and sensor | 191,625 | 144 | Excessive number of small partitions |

Counts assume all sensors are active and a non-leap year. The farm estimate
assumes the current average of seven sensors per farm.

Daily partitioning is chosen because warehouse jobs and daily reports need
time-range reads, and individual days must be independently reprocessable.
Historical daily objects are necessarily small; this is an accepted trade-off
for one consistent event-time layout. Hourly and entity-level partitioning
would make the small-files problem considerably worse.

A streaming batch groups readings by affected date rather than writing a
file for every reading. Each published date has one canonical Parquet object
at the current workload. The micro-batch cadence must be tuned against
warehouse freshness and the cost of rewriting affected daily objects.

### Quarantine

Messages that cannot be parsed, lack required fields or have no valid
`recorded_at` are stored separately instead of stopping ingestion or being
silently dropped. Invalid event identifiers or payload conflicts are also
quarantined.

Example:

```text
quarantine/kafka/sensor_readings/kafka_date=2026-10-01/messages.parquet
```

Quarantine data uses Parquet with the original binary payload, Kafka metadata
and an error reason. Its partition date is derived from the Kafka timestamp, which is available even if event time is
unusable. This does not change the event-time rule for regular readings.

Quarantine is not part of the normal analytical input. Non-empty quarantine
partitions are merged and replaced in the same way as raw sensor partitions,
deduplicating identical source messages using topic, partition, offset,
Kafka timestamp and original payload. Including the timestamp and payload
avoids treating different messages as duplicates solely because offsets
are reused after a topic recreation.

### Reprocessing and late arrivals

The replacement unit is one `recorded_date` partition.

For each affected date, the streaming job uses a controlled micro-batch
operation (for example, Spark
`foreachBatch`):

1. Read existing published readings for that date, if present.
2. Merge them with all incoming readings for that date.
3. Deduplicate logical readings by `event_id`. An identical repeat retains
   the already accepted reading and its provenance.
4. Preserve conflicting incoming messages in quarantine rather than silently
   choosing a different value for an already accepted identifier. If multiple
   distinct readings with the same identifier arrive before any is accepted,
   quarantine the conflicts for investigation.
5. Materialize and publish the complete merged date using the publication
   procedure below.

The simulator can resend history and live readings can arrive up to two
hours late. No valid reading is dropped merely because its event time is old.
The affected dates are determined from incoming data, not the current date.

The micro-batch may be retried after some objects have already been published.
Returning successfully to Spark only after raw and quarantine outputs are
published allows Spark to commit the batch progress. A retry merges with the
existing objects; checkpointing alone does not provide deduplication.

## PostgreSQL datasets

### Scope, format and partitioning

The operational entities and reference tables needed for analytics are
extracted. The authentication and authorization tables `users`,
`user_permissions` and `roles` are excluded: dashboard users are managed
separately and API credentials do not belong in analytical storage.

All included tables use Snappy-compressed Parquet. Their source identifiers,
foreign keys, timestamp values, nulls, decimal precision and soft-delete
flags are preserved according to the
operational data model.

The partition key is the UTC calendar month derived from `updated_at`
(epoch seconds). The month of a captured version does not change when an
extraction interval is retried on another date.

All keys below are relative to `urban-green-lake`.

| Dataset | Example key |
| --- | --- |
| `cities` | `raw/postgres/cities/updated_month=2026-10/changes.parquet` |
| `farms` | `raw/postgres/farms/updated_month=2026-10/changes.parquet` |
| `sensors` | `raw/postgres/sensors/updated_month=2026-10/changes.parquet` |
| `sensor_types` | `raw/postgres/sensor_types/updated_month=2026-10/changes.parquet` |
| `crops` | `raw/postgres/crops/updated_month=2026-10/changes.parquet` |
| `crop_categories` | `raw/postgres/crop_categories/updated_month=2026-10/changes.parquet` |
| `harvests` | `raw/postgres/harvests/updated_month=2026-10/changes.parquet` |
| `quality_grades` | `raw/postgres/quality_grades/updated_month=2026-10/changes.parquet` |
| `infrastructure_types` | `raw/postgres/infrastructure_types/updated_month=2026-10/changes.parquet` |
| `growing_system_types` | `raw/postgres/growing_system_types/updated_month=2026-10/changes.parquet` |

Most operational metadata and reference tables contain few rows and change
infrequently. Even the harvest table starts with about 50,000 rows. Monthly
change partitions avoid creating many files containing only a few changed
records. No empty partitions are created.

An unpartitioned history per table would become increasingly expensive to
rewrite. Daily change partitions would offer more precise pruning but more
small files. Unlike sensor readings, operational data does not justify
daily partitions at the current change volume.

For harvests, `harvested_at` remains the business event time and is preserved
without modification. The partition key describes row-version changes, not
when the harvest happened. Module 3 reconstructs current state and organizes
the warehouse for business-time queries. Reconstructing current state may
require older versions, so it cannot be limited to the most recent month.

### Incremental extraction and captured history

The initial load extracts all existing rows of the included tables. It
records a source-clock boundary before reading; subsequent incremental runs
start from that boundary so concurrent changes during the initial load can
be captured again rather than skipped.

Each later run queries rows changed within a fixed, half-open UTC interval
(`updated_at >= lower_bound` and `updated_at < upper_bound`), starting from
the last committed extraction watermark. Bounds are based on the source
clock and recorded before processing so retries use the same logical interval.

A bounded overlap of the previous interval handles second-level timestamp
boundaries and late-visible updates within that overlap. The overlap is
intentional, with duplicates removed during publication. The polling
implementation must verify its overlap against the expected transaction
lifetimes.

Rows with `is_deleted = true` are included. A deletion is a new recorded
version, not a request to remove earlier history from the lake.

The replacement unit is one table and one `updated_month` partition:

1. Read existing versions from the affected partition.
2. Merge the changed source rows with the existing versions.
3. Remove identical row versions, without deduplicating solely by primary key.
4. Publish the merged result.

The pair `(id, updated_at)` identifies a candidate version. Since timestamps
have second-level precision, two observed versions with the same pair but
different source-column values must be retained; identical full source rows
are duplicates. This preserves observed changes without claiming an ordering
that the source cannot provide.

A rerun may not return a previously captured version because PostgreSQL has
since overwritten it. The existing lake version is retained by the merge.
An empty extraction must not delete existing partitions.

Only after all affected outputs are published does the job advance the
watermark. The amount of data extracted follows the number of changed rows
rather than the total table size. Source query performance depends on the
available indexes and execution plan. Destination merge cost follows the
size of affected monthly partitions.

### Source history limitation

Incremental polling cannot recover intermediate changes overwritten before
they were observed. An overlapping time window also cannot guarantee capture
of transactions committed arbitrarily late after their `updated_at` value.

The proposed extraction therefore preserves every *captured* version,
including soft deletes. If the requirement means every database mutation,
including multiple updates between polls, a durable change log or Change
Data Capture is necessary. Its implementation is outside this ticket; the
partition layout is compatible with retaining such change history.

## Economics datasets

The source economics files are small UTF-8 CSV files. Each delivery is kept
in its original format, including its exact bytes and header.

The dataset is partitioned by the UTC date of delivery, not by individual
rows or by the month for which a tariff applies. Each file is a complete
snapshot of the corresponding dataset.

| Dataset | Records in seed file | Format | Example key |
| --- | ---: | --- | --- |
| Crop prices | 19 | CSV | `raw/economics/crop_prices/delivery_date=2026-10-01/090000-crop_prices.csv` |
| Grade price multipliers | 5 | CSV | `raw/economics/grade_price_multipliers/delivery_date=2026-10-01/090000-grade_price_multipliers.csv` |
| Energy tariffs | 96 | CSV | `raw/economics/energy_tariffs/delivery_date=2026-10-01/090000-energy_tariffs.csv` |
| Water tariffs | 96 | CSV | `raw/economics/water_tariffs/delivery_date=2026-10-01/090000-water_tariffs.csv` |
| Operating cost rates | 96 | CSV | `raw/economics/operating_cost_rates/delivery_date=2026-10-01/090000-operating_cost_rates.csv` |

Crop prices and grade multipliers have no time column. Preserving the
delivery date and time makes it possible to determine when a new price
list was received. It does not establish the actual business effective
date unless the finance team supplies that information.

The three tariff and cost datasets contain one row per month. The
original `month` column is preserved. Partitioning these CSV rows by
their business month would create individual-row objects and converting
these small files to Parquet would provide little benefit. Keeping
complete dated snapshots also preserves earlier versions when historical
tariff or cost values are corrected.

### Reprocessing and changed deliveries

The replacement unit is one complete delivery of one economics file.
The batch job uses the delivery's logical ingestion timestamp in UTC, not
the current time of an individual retry. The date and time form the object
key, as in the examples above. Each new logical delivery has its own
timestamp; retries use the original timestamp and input.

- An identical retry of a delivery uses the same key and does not create
  an additional snapshot.
- A new changed delivery uses a new timestamp and key; earlier deliveries
  are never overwritten or deleted.
- A new delivery with content identical to the latest snapshot need not
  create another snapshot. Existing keys are checked before this comparison.
- If the same delivery key already contains different bytes, the existing
  file is not overwritten. The changed file must be ingested as a new
  logical delivery, rather than assigning a new timestamp during a retry.

For example, if crop prices change on November 1:

```text
raw/economics/crop_prices/delivery_date=2026-10-01/090000-crop_prices.csv
raw/economics/crop_prices/delivery_date=2026-11-01/090000-crop_prices.csv
```

Both snapshots remain available. A rerun of either delivery does not
remove the other.

Module 3 selects one complete snapshot as of its requested delivery-time
cutoff (the latest snapshot not later than that cutoff), rather than
combining every version as distinct business rows. It then joins rates using the original
month, crop or quality-grade identifier. For undated price lists, the
delivery time is the observed change time, not a guaranteed effective date.

The design assumes that finance files are delivered in full. Partial
deliveries would require a separate ingestion contract.

## Object publication and pipeline state

Spark generates its own data file names. The design does not assume that
Spark can directly write a chosen name such as `readings.parquet`.

Each affected Parquet partition is replaced independently:

1. Read and merge the existing and incoming records as described above.
2. Write the complete replacement to a temporary prefix, using one output
   partition, and identify the single generated Parquet data object.
3. Copy that object directly to the stable destination key using the
   S3-compatible CopyObject operation. Do not delete the old object first.
4. Delete temporary output after successful replacement.

Example control prefixes:

```text
checkpoints/sensor_readings/stream/
watermarks/postgres/
staging/<pipeline>/<dataset>/<run_id>/<attempt_id>/
```

These prefixes belong to `urban-green-control`, not the data bucket.
The temporary prefix is only a working location for Spark output. It
avoids reading and overwriting the same path. It is not renamed: the job
explicitly copies the generated file and removes its temporary copy.

Only one writer may modify a given replacement unit at a time.
The job advances its streaming checkpoint or extraction watermark only
after the required output is successfully written. On failure, a retry
merges with the already published partitions and replaces its own output
without removing earlier records.

The current module needs checkpoints, extraction watermarks and
independent per-object replacement. It does not introduce a separate
commit-record protocol, pending-run records, version manifests or a
multi-object transaction mechanism. Readers use the published dataset
prefixes directly. More advanced publication mechanisms can be considered
if later modules require consistent snapshots across multiple objects.

The single-object replacement keeps object counts low at the current
volume but requires rewriting the affected partition. Its cost and
concurrent-read behavior must be tested during implementation. If the
volume justifies multiple files per partition, compaction and a more
advanced publication mechanism can be considered later.

## Analytical reading contract

- Sensor processing selects the relevant UTC date prefixes directly, using
  the dataset root as Spark's base path, or filters the `recorded_date`
  partition column. It then applies the exact `recorded_at` interval.
- Scheduled sensor transformations include a lookback for the expected
  two-hour arrival delay, including the previous UTC day when necessary.
  Initial historical data and explicit historical backfills are processed
  using their affected recorded-date ranges, not the arrival date.
  The exact transformation schedule is defined in Module 3.
- Operational partitions are selected by `updated_month` for change-history
  reads, then filtered by the requested change interval. Current-state
  reconstruction and business-time harvest queries are performed downstream.
- Economics readers select the required delivery snapshot for each dataset,
  read it in full and join the original business keys without combining
  different snapshot versions.
- Quarantine and control files are not part of business-data scans.

## Design summary

The design chooses daily event-time partitions for high-frequency telemetry,
monthly change-time partitions for sparse operational history, and dated
delivery snapshots for small finance files. It uses typed Parquet for
analytical datasets and retains original source CSV files, prior economics
deliveries and Kafka payloads.

A full daily PostgreSQL snapshot, blind append, blind overwrite of a
partition, per-sensor partitions, ingestion-time sensor partitioning and
filesystem-style renaming were rejected for the reasons described above.
The design preserves previously captured history, makes retries idempotent
at the replacement-unit level and keeps raw inputs separate from validation
and analytical modeling.
