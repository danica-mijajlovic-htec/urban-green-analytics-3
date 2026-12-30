# Sensor readings stream

The `spark-sensor-stream` service copies the `sensor-readings` Kafka topic into
the lake with Spark Structured Streaming.

## What it does

- Writes one Parquet file per UTC day of `recorded_at`:
  `raw/kafka/sensor_readings/recorded_date=YYYY-MM-DD/readings.parquet`.
- Keeps the values as sent and each message's payload, topic, partition,
  offset and timestamp.
- Sends messages that are not a valid reading to
  `quarantine/kafka/sensor_readings/`, with an `error_reason`.
- Matches messages by their place in Kafka, so a retried batch adds nothing. A
  reading that reaches the topic twice is kept twice.

`error_reason` is the first check that fails, in the order below. A message
missing several fields gets only the first field's reason.

| `error_reason` | Meaning |
| --- | --- |
| `invalid_json` | Empty or not exactly one valid JSON object |
| `invalid_event_id` | Missing, not a string or not a UUID |
| `invalid_serial_number` | Missing, not a string or blank |
| `invalid_recorded_at` | Missing, not a whole number, zero or less, or past the year 9999 |
| `invalid_value` | Missing, null or not a number. The strings `"NaN"` and `"Infinity"` count as numbers and are kept |

On start it reads the backlog without waiting, then runs a batch every 5
minutes. A batch has at most 100,000 messages. It uses one core of the cluster.

Each batch merges new rows into the day's file, writes the result to `staging/`
and copies it over the old file.

## Start and stop

```bash
docker compose up -d
docker compose stop spark-sensor-stream
docker compose start spark-sensor-stream
```

It continues from its checkpoint in
`urban-green-control/checkpoints/sensor_readings/stream/`. The first start reads
the whole topic, which took about 10 minutes for 1.7 million messages.

## Check that it keeps up

```bash
docker compose logs -f spark-sensor-stream | grep -E '"batchId"|"numInputRows"|"triggerExecution"|ERROR'
```

The Structured Streaming tab of http://localhost:4041 shows the same.

It is falling behind if `numInputRows` stays near 100,000 after the backlog, or
`triggerExecution` (milliseconds) stays above 300000, which is 5 minutes.

## Read everything again

Stop the job, delete the checkpoint folder and start it. Messages already in the
lake are not added twice.

Run only one copy of the job. Two copies would replace each other's day files,
and one starting up would clear the other's staging folder.

## Check that nothing is lost

```bash
docker compose exec spark-master \
  /opt/spark/bin/spark-submit /opt/etl/ingestion/check_lake.py
```

It compares the topic with the lake, message by message, up to the last batch
that is done. The last line is `OK` or `FAILED`.

To break the platform on purpose and run the same check after it:

```bash
bash etl/ingestion/break_stream.sh kill spark-worker
bash etl/ingestion/break_stream.sh
```

The second one stops and kills every service in turn and takes about an hour.
Both delete the readings, the quarantine and the checkpoint in your local lake,
and ask before they start. The stream fills them again from the topic. What the
stream survives and why is in
[streaming-guarantees.md](../../docs/streaming-guarantees.md).
