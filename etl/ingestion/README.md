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
