# Sensor readings ingestion

A Spark Structured Streaming job that copies the `sensor-readings` topic into
the data lake, following `docs/data-lake.md`.

## What it does

- Reads from the beginning on its first start, later from its checkpoint.
- Parses each message against an explicit schema.
- Writes one Parquet object per `recorded_date`, the UTC day of `recorded_at`.
- Keeps values as sent, including out-of-range ones.
- Merges new readings with the published object and deduplicates by `event_id`.

| Output | Location |
|---|---|
| Readings | `urban-green-lake/raw/kafka/sensor_readings/` |
| Quarantine | `urban-green-lake/quarantine/kafka/sensor_readings/` |
| Checkpoint | `urban-green-control/checkpoints/sensor_readings/stream/` |

During initial catch-up, it processes available messages without waiting for
the trigger interval. After catching up, it processes new messages every
5 minutes. It reads at most 200,000 messages per batch and uses one core
of the cluster.

## Quarantine

A message that can't be used doesn't stop the job. It is stored with its
original payload, Kafka metadata and one of these values of `error_reason`:

| `error_reason` | Meaning |
|---|---|
| `invalid_json` | The value isn't valid JSON |
| `missing_or_wrong_type_field` | A field is missing or has the wrong type |
| `invalid_recorded_at` | The time is before 2000 or after 2100 |
| `invalid_event_id` | `event_id` isn't a lowercase UUID |
| `conflicting_event_id` | Same `event_id`, different content |

## Start and stop

```bash
docker compose up -d --build
docker compose stop spark-streaming
docker compose start spark-streaming
```

## Is it keeping up?

```bash
docker compose logs -f spark-streaming
```

A batch prints `batch N: ... dates` and then `batch N: done`.

Open [http://localhost:4041](http://localhost:4041) and the Structured Streaming tab. During the initial catch-up, Spark processes all currently available Kafka messages without waiting for the 5-minute trigger interval. After catching up, the streaming query continues processing new messages at 5-minute intervals. A batch should take less than the trigger interval, and the processing rate should not stay below the input rate.
## Limitations

- Duplicates are found only within the same `recorded_date`.
- The key of this job can't read the dataset root, only single objects.

## Tests

The tests need Java 17 or newer on your machine.

```bash
uv run pytest etl/ingestion --no-cov
```
