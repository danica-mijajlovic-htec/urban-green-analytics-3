# Sensor readings ingestion

The streaming job reads sensor readings from Kafka using Spark
Structured Streaming and stores them as Parquet in the data lake.

## Processing

On its first run, the job reads the `sensor-readings` topic from
the earliest available offsets. On subsequent runs, it resumes
from its checkpoint.

At startup, the job removes leftover staging objects from previous
failed executions and processes the available Kafka backlog using
the `availableNow` trigger, without waiting between micro-batches.

Once the backlog has been processed, the job switches to regular
streaming with a five-minute trigger by default. Both phases use
the same checkpoint.

Each micro-batch:

1. Parses Kafka messages against an explicit schema.
2. Separates valid readings from malformed or incomplete messages.
3. Derives the partition date from `recorded_at` in UTC.
4. Merges incoming readings with existing daily partitions.
5. Publishes the resulting Parquet files to MinIO.

Sensor values are preserved without range validation. Out-of-range
values are handled by downstream data quality processing.

The original binary payload, Kafka topic, partition, offset and
timestamp are preserved.

Identical readings are not added again. Previously accepted
readings retain their original values and Kafka metadata.
Conflicting incoming readings are quarantined. If conflicting
readings arrive within the same batch before any has been accepted,
all conflicting messages are quarantined.

## Data lake layout

| Purpose | Location |
| --- | --- |
| Readings | `urban-green-lake/raw/kafka/sensor_readings/recorded_date=YYYY-MM-DD/readings.parquet` |
| Quarantine | `urban-green-lake/quarantine/kafka/sensor_readings/kafka_date=YYYY-MM-DD/messages.parquet` |
| Checkpoint | `urban-green-control/checkpoints/sensor_readings/` |
| Staging | `urban-green-control/staging/sensor_readings/` |

Late readings are merged into the partition corresponding to
their recording date rather than their arrival date.

Each affected partition is written to staging before its Parquet
object is copied to the final location. Temporary objects are
removed after successful publication. Leftover staging objects
are cleaned up when the job starts.

## Quarantine

Rejected messages are stored with their original binary payload,
Kafka metadata and an `error_reason`. Quarantine partitions are
derived from the Kafka timestamp in UTC.

| Error reason | Meaning |
| --- | --- |
| `malformed_json_or_invalid_type` | The payload is not valid JSON or cannot be parsed against the reading schema. |
| `missing_serial_number` | The sensor serial number is missing, null, empty or contains only whitespace. |
| `invalid_serial_number_type` | The serial number is not a JSON string. |
| `missing_or_invalid_recorded_at` | The recording timestamp is missing, null or could not be parsed as an integer. |
| `invalid_recorded_at` | The recording timestamp is outside the supported UTC date range (years 0001–9999). |
| `missing_or_invalid_value` | The measurement is missing, null or could not be parsed as a numeric value. |
| `invalid_event_id` | The event identifier is missing or does not match the expected deterministic UUID. |
| `conflicting_event_id` | Messages with the same event identifier contain different reading data. |

Parsing and classification checks are evaluated in the order shown
above. If a message fails multiple checks, only the first matching
error reason is recorded.

Conflicting event identifiers are checked separately during merging,
after structural validation has passed.

Quarantine messages are merged without duplicating identical
source messages when a batch is retried.

## Single-writer requirement

Only one instance of the sensor readings ingestion job may run at
a time.

Concurrent instances can overwrite each other's daily Parquet
files, interfere with checkpoint progress and remove another
instance's temporary staging objects.

Do not scale the ingestion service to multiple replicas.

## Configuration

| Environment variable | Default |
| --- | --- |
| `STREAMING_KAFKA_BOOTSTRAP_SERVERS` | `kafka:9092` |
| `STREAMING_KAFKA_TOPIC` | `sensor-readings` |
| `STREAMING_MAX_OFFSETS_PER_TRIGGER` | `100000` |
| `STREAMING_TRIGGER_INTERVAL` | `5 minutes` |
| `STREAMING_SPARK_CORES` | `1` |
| `STREAMING_EXECUTOR_MEMORY` | `1g` |
| `STREAMING_UI_PORT` | `4041` |

The offset limit prevents the entire Kafka history from being
processed in a single micro-batch. It applies to both backlog
processing and regular streaming.

During backlog processing, batches run without waiting for the
configured time interval.

During regular streaming, the trigger interval limits frequent
writes to the lake.

By default, the job uses one Spark executor core, leaving
resources available for other applications.

## Start and stop

Start the platform:

```bash
docker compose up -d
```

Start only the ingestion service and its dependencies:

```bash
docker compose up -d sensor-readings-ingestion
```

Stop the ingestion service:

```bash
docker compose stop sensor-readings-ingestion
```

The checkpoint remains in MinIO, allowing the job to resume
processing after a restart. The job catches up with messages that
arrived while it was stopped before returning to regular streaming.

## Monitoring

Check the service status:

```bash
docker compose ps sensor-readings-ingestion
```

Follow the driver logs:

```bash
docker compose logs -f sensor-readings-ingestion
```

The driver logs indicate when backlog processing starts and
finishes, when regular streaming starts, and when each micro-batch
is successfully published.

The Spark application UI is available at
http://localhost:4041 by default.

In the Structured Streaming tab, monitor:

- Input and processing rates.
- Micro-batch duration.
- Number of processed input rows.
- Progress through Kafka offsets.

During backlog processing, batches run without waiting between
triggers. During regular streaming, batch duration should generally
remain below the configured trigger interval.

Compare the stream's end offsets, reported in its progress logs,
with Kafka's latest offsets:

```bash
docker compose exec kafka-broker \
  /opt/kafka/bin/kafka-get-offsets.sh \
  --bootstrap-server kafka:9092 \
  --topic sensor-readings \
  --time -1
```

An increasing difference between Kafka's latest offsets and the
stream's processed offsets indicates that ingestion is falling
behind. Matching offsets indicate that the stream has caught up.

The Spark master and worker UIs show allocated cluster resources.

Published Parquet files, quarantined messages and checkpoints
can be inspected in the MinIO console at http://localhost:9001.

## Tests

The ingestion tests require Java 17, as they use a local PySpark
session.

Run the tests from the repository root:

```bash
uv run --locked python -m pytest etl/ingestion/tests/ -o addopts=""
```

The tests cover parsing, preservation of out-of-range values,
invalid messages, late readings, duplicate readings, conflicts
and idempotent merging.