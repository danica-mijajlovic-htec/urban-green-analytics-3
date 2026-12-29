# Streaming sensor readings into the lake

Kafka keeps the readings as messages, one after another. This job copies them
into the data lake as Parquet, one file per day, so that the warehouse can read
them. It runs all the time, as the service `spark-readings-ingestion`.

## What happens to a batch

The job is a Spark Structured Streaming query. Every 5 minutes it takes the new
messages from the topic `sensor-readings` and does this:

1. **Parses** every message against a schema and looks for errors.
2. **Reads** the days that the new readings belong to, if they are already in
   the lake. The day comes from `recorded_at` in UTC, so a late reading goes to
   the day it was taken.
3. **Merges** the old rows with the new ones. A message is known by its place in
   Kafka, so a repeated batch adds nothing.
4. **Replaces** the file of each of those days. Spark writes the new file to a
   temporary place, and then it is copied over the old one. The old file is
   never deleted first, so a day is always readable.
5. **Saves a checkpoint**, which says how far in the topic it got.

| What | Where |
| --- | --- |
| Readings | `urban-green-lake/raw/kafka/sensor_readings/recorded_date=2026-10-01/readings.parquet` |
| Rejected messages | `urban-green-lake/quarantine/kafka/sensor_readings/kafka_date=2026-10-01/messages.parquet` |
| Checkpoint | `urban-green-control/checkpoints/sensor_readings/stream/` |
| Temporary files | `urban-green-control/staging/sensor_readings/` |

Every row also keeps the original message and its Kafka topic, partition, offset
and timestamp. The layout follows [the lake design](../../docs/data-lake.md).

### Messages that are not a reading

A message goes to quarantine, with the reason in the column `error`, when:

- it isn't a JSON object
- a field is missing or has the wrong type
- `event_id` isn't a UUID, or `serial_number` is empty
- `recorded_at` can't be a time in seconds, for example because it is in
  milliseconds

A strange value is not an error. A temperature of 900 degrees is stored as it
came, and the warehouse decides what to do with it.

### A reading that was sent twice

If the same reading reaches Kafka twice, it is two messages and two rows in the
lake, with the same `event_id` and different offsets. The lake keeps what
arrived, and the warehouse removes the duplicate.

### If the job is interrupted

Spark repeats the batch that wasn't finished. Some of its days may already be in
the lake, but the merge recognizes those messages, so nothing is lost or stored
twice.

## Files

| File | What it does |
| --- | --- |
| `readings.py` | Parses, checks and merges. It doesn't need Kafka or the lake |
| `lake.py` | Reads and replaces days in the lake |
| `stream_readings.py` | Connects the two and runs the stream |

## Start and stop

It starts with the rest of the platform. To control only this job:

```bash
docker compose up -d --build spark-readings-ingestion
docker compose stop spark-readings-ingestion
```

It can be stopped at any time and continues where it left off. After a change in
the code, restart it with `docker compose restart spark-readings-ingestion`.

When it starts, it first takes everything that is waiting, one batch right after
another, and only then waits 5 minutes between batches. The first start read the
whole history, 1.57 million messages, in 16 batches and two and a half minutes.

## Is it keeping up?

```bash
docker compose logs --tail 200 spark-readings-ingestion | grep "INFO ingestion"
```

There should be a line for every 5 minutes in which something arrived:

```text
INFO ingestion batch 18: 526 readings, 2 messages to quarantine
```

The job is falling behind when many batches in a row have about 100,000
readings, the most that one batch takes, or when a batch needs more than 5 minutes. Normally
it needs a few seconds. The tab Structured Streaming on http://localhost:4041
shows the input rate and the duration of every batch.

If the messages to quarantine grow, somebody is sending something new. The
column `error` says what is wrong.

## Settings

They are at the top of `stream_readings.py`, except for the cores.

| Setting | Value | Why |
| --- | --- | --- |
| `TRIGGER` | 5 minutes | Every batch rewrites the current day. More often would cost more, less often would make the lake late |
| `MAX_MESSAGES_PER_BATCH` | 100,000 | The history doesn't fit in one batch. This is about 190 days of it |
| `spark.cores.max` | 1 | In `docker-compose.yaml`. The worker has 2 cores and a stream never gives its cores back, so one stays free for other jobs |

## Read the topic from the beginning

This is needed after the topic was deleted and filled again, because the
checkpoint then points to messages that no longer exist and the job stops with
an error.

1. `docker compose stop spark-readings-ingestion`
2. In the MinIO console, http://localhost:9001, delete the folder
   `checkpoints/sensor_readings/stream` in `urban-green-control`.
3. `docker compose up -d spark-readings-ingestion`

The new topic has new messages, so the same readings would be stored again, next
to the old ones. To avoid that, in step 2 also delete the folders
`raw/kafka/sensor_readings` and `quarantine/kafka/sensor_readings` in
`urban-green-lake`.

## Limits

Only one copy of the job may run. Two would overwrite each other's files.
