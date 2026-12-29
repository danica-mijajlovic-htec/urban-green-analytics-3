# Sensor readings stream

Moves sensor readings from Kafka to the lake. It runs all the time as the `spark-sensor-stream` service,
on the cluster described in `services/spark/README.md`.

## What it does

When it starts, the job first reads everything that is waiting in Kafka, without a pause. After that it
looks for new messages every 5 minutes. For each batch of messages:

1. It parses each message against a fixed schema.
2. It joins the good readings with those already in the lake for the same days, each `event_id` once.
3. It replaces the file of each affected day.
4. It records in the checkpoint that the batch is done.

| What | Where |
|---|---|
| Readings | `urban-green-lake/raw/kafka/sensor_readings/recorded_date=<day>/readings.parquet` |
| Bad messages | `urban-green-lake/quarantine/kafka/sensor_readings/kafka_date=<day>/messages.parquet` |
| Checkpoint | `urban-green-control/checkpoints/sensor_readings/stream/` |

A reading goes to the UTC day on which it was taken, even if it arrives late. Values that are out of
range are stored as they came. Each row also keeps the original message and its Kafka topic, partition,
offset and timestamp.

### Bad messages

These go to quarantine with the original message and the reason in `error`, and the job carries on:

| `error` | Meaning |
|---|---|
| `invalid JSON or type` | It isn't JSON, or a field has the wrong type |
| `missing: <fields>` | Required fields are missing |
| `invalid event_id`, `invalid recorded_at` | The value can't be an identifier or a time |
| `conflicting event_id` | The `event_id` belongs to a different reading. The stored one stays |

They are filed by the day they reached Kafka, because their own time may be missing.

### If it stops halfway

The checkpoint moves only after the lake is written, so an unfinished batch runs again. Running it twice
changes nothing, because each `event_id` is stored once.

## Files

| File | What it does |
|---|---|
| `stream_readings.py` | Reads Kafka and runs the batches |
| `readings.py` | Parses, checks and merges readings. Knows nothing about Kafka or the lake |
| `lake.py` | Reads and replaces the daily files |

## Settings

| Setting | Value | Why |
|---|---|---|
| Trigger | None while catching up, then 5 minutes | Sensors report every 10 minutes, so more often would only rewrite files |
| `maxOffsetsPerTrigger` | 200,000 | The history is read in parts and not all at once |
| `startingOffsets` | `earliest` | The first start reads the whole topic. Later the checkpoint decides |
| `spark.cores.max` | 1 | The other core stays free for other jobs |

## Start and stop

```bash
docker compose up -d
docker compose stop spark-sensor-stream
docker compose start spark-sensor-stream
```

After a stop it carries on from the checkpoint. The first start reads the whole history without
waiting between batches, which takes about 5 minutes.

## Is it keeping up?

```bash
docker compose logs spark-sensor-stream | grep Batch
```

```text
Batch 1: 199999 messages, 0 to quarantine, 382 days written in 32 s
```

- **Time:** a batch should take well under 5 minutes.
- **Messages:** close to 200,000 in every batch means that it's still catching up. Once it has caught up,
  a batch has about 525 messages, one from each sensor.

The **Structured Streaming** tab on http://localhost:4041 shows the input rate and how long each batch
takes.

## Tests

They need Java 17 or 21, but not Kafka or MinIO:

```bash
uv run pytest etl/tests --no-cov
```