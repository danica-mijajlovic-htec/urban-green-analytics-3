# Sensor streaming recovery

## Overview

The sensor stream reads Kafka messages from `sensor-readings` and publishes
them as Parquet in MinIO.

The pipeline preserves each Kafka message exactly once in the published lake.
A reading published to Kafka multiple times is preserved multiple times
when the messages have distinct Kafka positions.

Business-level deduplication by `event_id` belongs to the warehouse, not
the ingestion pipeline.

## Checkpoint and recovery

The streaming checkpoint is stored at:

```text
s3a://urban-green-control/checkpoints/sensor_readings/stream/
```

The checkpoint contains the streaming query identity, source information,
offset logs and commit logs.

- `metadata` identifies the streaming query.
- `offsets/` records the offset boundaries for individual micro-batches.
- `commits/` identifies successfully completed micro-batches.
- `sources/` contains source-specific recovery information.
- Stateful queries can also store operator state when required.

An offset log without a corresponding commit means that the batch has
started but has not been recorded as complete.

After a restart, Spark uses the checkpoint to resume processing.
The `startingOffsets=earliest` setting applies to a new query without
an existing checkpoint.

## Exactly-once guarantees

The pipeline relies on three properties:

1. Kafka retains messages and allows them to be replayed.
2. The streaming checkpoint persists independently of the container.
3. The publishing operation is idempotent.

The stream uses `foreachBatch` instead of Spark's native streaming file sink.

For each affected day, publishing reads existing data, merges incoming
messages, removes repeated source messages and writes the replacement to
staging. The completed object is then copied to its stable destination.

The message identity consists of:

- topic;
- partition;
- offset;
- Kafka timestamp;
- original payload.

Therefore, replaying the same message does not introduce another copy.
Sending the same reading to Kafka again creates a different Kafka position
and both messages are preserved.

The native file sink uses `_spark_metadata` to identify committed output
files. Our implementation does not use this mechanism. It publishes one
canonical Parquet object per affected day instead.

Publication is atomic at the individual object level, not across all
affected dates and both raw and quarantine outputs. An interrupted batch
may temporarily leave the lake partially updated. Retrying the batch
merges the already published data and completes the remaining output.

Staging is cleared when the stream starts. Only one streaming writer may
use these output and staging paths at a time.

## Spark master recovery

Testing revealed that restarting the standalone Spark master could leave
the streaming container running without an active application or executor.

Before the fix, batch 23 remained unfinished after the master restarted.
The checkpoint showed started batch 23 and committed batch 22. The master
UI showed one live worker but zero running applications.

The master now uses filesystem-based recovery:

```text
spark.deploy.recoveryMode=FILESYSTEM
spark.deploy.recoveryDirectory=/opt/spark/work-dir/recovery
```

The recovery directory is stored in the `spark-master_data` Docker volume.

It contains information about registered applications and workers. After
a master restart, this information allows the existing streaming
application and worker to re-register.

During the stop test after the fix, the master reported:

```text
New state: RECOVERING
Trying to recover app: app-20261230220813-0001
Application has been re-registered: app-20261230220813-0001
Worker has been re-registered
Recovery complete in 141 ms - resuming operations!
```

The 141 ms measurement refers to the master's internal recovery phase,
not the total container restart or batch recovery time.

Master recovery and streaming checkpoint recovery are separate mechanisms.
The master recovers cluster registrations, while the streaming
checkpoint recovers processing progress.

This is single-master recovery, not a highly available multi-master
deployment. It requires the recovery volume to remain available.

## Verifying the lake

Run the verifier using the project's Spark image:

```bash
docker compose run --rm --no-deps spark-sensor-stream \
  /opt/spark/bin/spark-submit \
  /opt/etl/jobs/verify_sensor_stream.py
```

For faster verification on a development machine, the same check can run
in local Spark mode:

```bash
docker compose run --rm --no-deps spark-sensor-stream \
  /opt/spark/bin/spark-submit \
  --master 'local[4]' \
  --driver-memory 3g \
  --conf spark.sql.sources.parallelPartitionDiscovery.parallelism=32 \
  /opt/etl/jobs/verify_sensor_stream.py
```

The verifier reads the offset boundaries of the latest completed batch
and compares Kafka messages with both raw and quarantine records.

It checks:

- missing records;
- unexpected records within the checked range;
- duplicate Kafka positions;
- differences in the original payload or Kafka timestamp.

The comparison uses `exceptAll`, preserving row multiplicities.

Records beyond the committed offset boundaries are excluded because they
may belong to an unfinished batch. A successful result therefore proves
consistency within the committed range, not that the stream has caught up
with the latest Kafka offsets.

For the restart tests, the producer was stopped and the stream was
allowed to catch up. The streaming job was then stopped before running
the verifier to avoid concurrent replacement of Parquet objects.

## Reproducing restart tests

Inspect the latest available Kafka offsets:

```bash
docker compose exec -T kafka-broker \
  /opt/kafka/bin/kafka-get-offsets.sh \
  --bootstrap-server kafka:9092 \
  --topic sensor-readings \
  --time -1
```

Inspect started and committed batches:

```bash
docker compose exec -T minio-data-lake sh -c '
CP=local/urban-green-control/checkpoints/sensor_readings/stream
mc ls "$CP/offsets/"
mc ls "$CP/commits/"
'
```

Read the latest committed offset boundaries:

```bash
docker compose exec -T minio-data-lake sh -ec '
CP=local/urban-green-control/checkpoints/sensor_readings/stream
BATCH=$(mc ls "$CP/commits/" |
  awk "{print \$NF}" |
  grep -E "^[0-9]+$" |
  sort -n |
  tail -1)
echo "Last committed batch: $BATCH"
mc cat "$CP/offsets/$BATCH"
'
```

### Streaming job, Spark worker, master and Kafka broker

Before each test, stop the simulator and streaming job. Publish a
controlled backlog of 100,000 existing message values:

```bash
docker compose exec -T kafka-broker bash -o pipefail -c '
/opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server kafka:9092 \
  --topic sensor-readings \
  --partition 0 \
  --offset 0 \
  --max-messages 100000 |
/opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server kafka:9092 \
  --topic sensor-readings
'
```

These messages receive new Kafka offsets and must be retained.

Start the stream:

```bash
docker compose start spark-sensor-stream
```

Wait until the latest offset log identifies a batch that is not yet
present in the commit log.

Interrupt the selected service using either:

```bash
docker compose stop <service>
docker compose kill <service>
```

Restart that service:

```bash
docker compose start <service>
```

Test the following services individually:

- spark-sensor-stream
- spark-worker
- spark-master
- kafka-broker

Wait until committed offsets match Kafka end offsets. Stop the streaming
job and run the verifier.

Do not manually restart the streaming driver during worker or master
recovery tests. This would hide whether the existing application can
recover.

### Simulator

The simulator was tested with both `stop` and `kill`.

For quicker tests, a temporary Compose override set the reading interval
to one minute and disabled artificial delays. This did not modify the
repository configuration.

For each test:

1. Start the streaming job and simulator.
2. Confirm that Kafka offsets increase.
3. Stop or kill the simulator.
4. Restart the simulator and confirm new Kafka messages arrive.
5. Stop the simulator to freeze the test input.
6. Wait until all available offsets are committed.
7. Stop the streaming job and run the verifier.

The controlled stop returned exit code 0, while the kill returned 137.

These tests establish that every message that reached Kafka is preserved.
They do not guarantee recovery of readings that existed only in the
simulator's memory and were never published to Kafka.

## Test results

The initial load started with empty sensor output and checkpoint
directories while retaining the complete Kafka history.

The following results were obtained on 30 December 2026.

| Scenario | Batch | Kafka | Lake | Missing | Unexpected | Duplicate positions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial history | 17 | 1,704,676 | 1,704,676 | 0 | 0 | 0 |
| Stream stop | 18 | 1,804,676 | 1,804,676 | 0 | 0 | 0 |
| Stream kill | 19 | 1,904,676 | 1,904,676 | 0 | 0 | 0 |
| Worker stop | 20 | 2,004,676 | 2,004,676 | 0 | 0 | 0 |
| Worker kill, repeated test | 22 | 2,204,676 | 2,204,676 | 0 | 0 | 0 |
| Master stop, after fix | 24 | 2,404,676 | 2,404,676 | 0 | 0 | 0 |
| Master kill, after fix | 25 | 2,504,676 | 2,504,676 | 0 | 0 | 0 |
| Kafka stop | 26 | 2,604,676 | 2,604,676 | 0 | 0 | 0 |
| Kafka kill | 27 | 2,704,676 | 2,704,676 | 0 | 0 | 0 |
| Simulator stop | 30 | 2,851,823 | 2,851,823 | 0 | 0 | 0 |
| Simulator kill | 32 | 2,883,379 | 2,883,379 | 0 | 0 | 0 |
| Final verification | 33 | 2,883,381 | 2,883,381 | 0 | 0 | 0 |

An earlier worker kill attempt required restarting the streaming driver
because verification was started while the worker was still stopped.
The isolated worker kill test was repeated successfully.

Before the master recovery fix, batch 23 did not progress during the
observation period. After the configuration change and a manual stream
restart, the backlog was completed. The subsequent master stop and
kill tests passed without manually restarting the streaming driver
during recovery.

## Duplicate and late readings

A valid reading was constructed from an existing sensor message with a
new event ID and a recorded timestamp approximately 120 minutes before
publication:

```json
{
  "event_id": "bc0619ac-fa3b-4c18-a8e6-4a48aba4892d",
  "serial_number": "UG-001-2-D8B993",
  "recorded_at": 1798663268,
  "value": 58.09
}
```

The same payload was published twice using the Kafka console producer.

Both rows were found in:

```text
raw/kafka/sensor_readings/recorded_date=2026-12-30/readings.parquet
```

The verification used the event ID to select the rows and calculated
the difference between `kafka_timestamp` and `recorded_at`.

| Partition | Offset | Kafka timestamp (UTC) | Delay in seconds |
| ---: | ---: | --- | ---: |
| 2 | 1021631 | 2026-12-30 22:41:19.085 | 7211 |
| 2 | 1021632 | 2026-12-30 22:41:19.114 | 7211 |

Both copies retained their original recorded time, serial number and
reading value.

The observed delay was 120 minutes and 11 seconds. The extra seconds
come from preparing and publishing the test message.

This was a controlled late-message injection, not a reading held in the
simulator for two hours. It verifies that ingestion accepts readings
at and beyond the nominal maximum simulator delay.

To reproduce the query in Spark:

```python
from pyspark.sql import functions as sf

rows = spark.read.parquet(
    "s3a://urban-green-lake/raw/kafka/sensor_readings/"
    "recorded_date=2026-12-30/readings.parquet"
)

rows.where(sf.col("event_id") == "bc0619ac-fa3b-4c18-a8e6-4a48aba4892d").select(
    "event_id",
    "partition",
    "offset",
    "recorded_at",
    "kafka_timestamp",
    (sf.col("kafka_timestamp").cast("long") - sf.col("recorded_at")).alias(
        "delay_seconds"
    ),
).show(truncate=False)
```

## Resetting the test environment

Each replay adds another 100,000 messages to Kafka and eventually to
the lake. Repeating tests does not return the environment to its
original size.

To repeat only the initial lake load, preserve the Kafka topic and
reset the sensor raw output, quarantine output and corresponding
checkpoint together.

Stop the simulator and stream before performing any reset. Back up
existing data if it must be preserved.

The following procedure is destructive and is intended only for a
disposable local development environment.

```bash
docker compose stop sensor-simulator spark-sensor-stream

read -r -p "Type RESET SENSOR DATA to clear the local sensor lake: " CONFIRM

if [ "$CONFIRM" = "RESET SENSOR DATA" ]; then
    docker compose exec -T minio-data-lake sh -ec '
    mc alias set local http://localhost:9000 \
      "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

    mc rm --recursive --force \
      local/urban-green-lake/raw/kafka/sensor_readings/

    mc rm --recursive --force \
      local/urban-green-lake/quarantine/kafka/sensor_readings/

    mc rm --recursive --force \
      local/urban-green-control/checkpoints/sensor_readings/
    '
else
    echo "Reset cancelled"
fi
```

Starting the stream after this reset replays all retained Kafka messages,
including deliberately repeated readings from previous tests.

To return to a fresh Kafka history as well, the local `sensor-readings`
topic must also be deleted and recreated by `kafka-broker-setup`, and the
simulator must regenerate its history. This additionally destroys the
existing Kafka messages and requires explicit approval.

Use `kafka-topics.sh --delete --topic sensor-readings` only on the
disposable local broker, wait until the topic is removed, then run:

```bash
docker compose run --rm --no-deps kafka-broker-setup
```

Restore the simulator's normal configuration before starting it.

The full Kafka reset procedure was not executed during these tests.
The initial history test retained the existing Kafka messages and
reset only the backed-up sensor output and checkpoint.

Never remove unrelated buckets or PostgreSQL volumes to reset this
stream.

## Limitations

The guarantees depend on the following conditions:

- Kafka retains the source messages required for replay.
- The checkpoint and published objects remain accessible.
- The streaming query remains compatible with the checkpoint.
- Only one writer updates the sensor output and staging prefixes.
- Master recovery state remains available across master restarts.

Deleting the checkpoint loses processing progress. With the current
merge-based publishing logic, replaying identical source messages is
expected to remain idempotent, provided the records and partitioning
rules are unchanged. However, deleting a checkpoint is not normal
restart recovery and was not independently tested here.

Changing the topic, output paths, parsing rules or query structure
can invalidate existing recovery assumptions. Such changes may require
a planned migration or controlled rebuild.

Deleting or recreating Kafka topics can invalidate offset identity.
The verifier assumes a single topic incarnation and checks messages
within the committed offset range. It cannot prove the existence of
messages that are no longer available from Kafka.

A lost master recovery volume prevents restoration of the master's
previous application registrations.

The tests cover individual service failures, not simultaneous loss of
all services, volumes or the host.

## References

- https://spark.apache.org/docs/4.0.2/spark-standalone.html
- https://spark.apache.org/docs/4.0.2/streaming/getting-started.html
- https://spark.apache.org/docs/4.0.2/streaming/structured-streaming-kafka-integration.html
- https://docs.docker.com/reference/cli/docker/compose/kill/
