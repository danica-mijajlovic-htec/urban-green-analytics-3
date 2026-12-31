# Streaming recovery

What the sensor stream (`etl/ingestion/stream.py`) survives, why, how it was
checked and what would still break it.

## What the checkpoint holds

The checkpoint is in `urban-green-control/checkpoints/sensor_readings/stream/`.

| Entry | Content |
| --- | --- |
| `metadata` | The id of the query |
| `sources/` | The offsets the query first started from |
| `offsets/N` | Where batch `N` ends in every partition, written before the batch runs |
| `commits/N` | Batch `N` finished, written after `write_batch` returns |

There is no `state/` folder, because the query has no aggregation, join or
watermark. If `offsets` is one batch ahead of `commits`, that batch was
interrupted and runs again with the same offsets.

## The guarantee

Every message on the topic ends up in the lake (`raw/` or `quarantine/`)
exactly once. It needs all of these:

1. **Replay.** Kafka keeps every message (`retention.ms=-1`), and the
   checkpoint records the exact range of each batch.
2. **Commit after writing.** A batch is committed only when both datasets are
   published.
3. **Idempotent publishing.** For each affected date the job reads the
   published file, adds the batch and drops duplicates by topic, partition,
   offset, Kafka timestamp and payload.

Spark only guarantees that a batch runs **at least once**. Step 3 is what turns
that into exactly once.

The job writes with `foreachBatch`, not the Spark file sink, so there is no
`_spark_metadata` folder. Each date is one file, replaced by a single object
copy, so a reader sees the old or the new version of that file. A batch that
covers several dates is not published atomically: during a batch some dates can
be updated and others not yet.

A reading sent to the topic twice is two messages with two offsets, so it is in
the lake twice. The warehouse removes it later.

Late readings are merged into the file of their `recorded_date`. There is no
watermark, so no reading is too late.

## What it survives

| Failure | Offsets / commits | Recovery | Lake |
| --- | --- | --- | --- |
| Stream job killed | 3 / 2 | Started by hand, batch 3 repeated | Exact |
| Stream job stopped | 4 / 3 | Started by hand, batch 4 repeated | Exact |
| Spark master and worker killed | 4 / 3 | Automatic after about 60 s | Exact |
| Spark master and worker stopped | 4 / 3 | Automatic | Exact |
| Kafka killed for 3 minutes | 4 / 3 | Job restarted by Docker 9 times, then resumed | Exact |
| Kafka stopped for 1 minute | 3 / 2 | Query terminated, then resumed | Exact |
| Simulator killed | not applicable | Resumed from the end of the topic | Exact |
| Simulator stopped | not applicable | Resumed from the end of the topic | Exact |

`docker compose kill` and `stop` count as a manual stop, so Docker does not
restart the killed container itself. It has to be started again. "Automatic"
in the table means that the stream job recovers without a restart once the
Spark containers are started again.

### A gap that was fixed: restarting the Spark master

Before the fix, killing the master and worker left the stream hanging. The new
master listed a live worker and **no applications**, and the stream stayed at
offsets 4, commits 3. The driver process did not exit, so Docker had no reason
to restart it.

The master now uses `spark.deploy.recoveryMode=FILESYSTEM` and keeps its state
in the `spark-master_data` volume. After a restart it reconnects to the
running driver. It waits about 60 seconds for the workers it remembers before
it starts a new executor.

## How it was checked

`etl/ingestion/check_exactly_once.py` compares the topic with every published
file:

```bash
docker compose exec spark-master \
  /opt/spark/bin/spark-submit /opt/etl/ingestion/check_exactly_once.py
```

The check compares only up to the offsets of the last committed batch, so
the stream and the simulator can keep running.

For the stream, Spark and Kafka tests the lake and the checkpoint were deleted
first, so the job rebuilt everything from the topic (19 batches). A message
lost by the failure would then really be missing. This also covers the first
start with the whole history.

```bash
docker compose stop spark-sensor-stream
docker compose exec minio-data-lake sh -c '
  mc alias set lake http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
  mc rm -r --force lake/urban-green-lake/raw/kafka/sensor_readings/ \
    lake/urban-green-lake/quarantine/kafka/sensor_readings/ \
    lake/urban-green-control/checkpoints/sensor_readings/stream/'
docker compose start spark-sensor-stream
# At batch 2 or 3, kill or stop the service under test, then start it again.
```

Never delete the published files or the checkpoint like this unless Kafka
still holds every message.

### Results

| After | On topic | In lake | Missing | Extra | Offsets twice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 1,820,177 | 1,820,177 | 0 | 0 | 0 |
| Stream job kill and stop | 1,820,177 | 1,820,177 | 0 | 0 | 0 |
| Spark kill and stop | 1,822,277 | 1,822,277 | 0 | 0 | 0 |
| Kafka kill and stop | 1,822,277 | 1,822,277 | 0 | 0 | 0 |
| Simulator kill | 1,825,426 | 1,825,426 | 0 | 0 | 0 |
| Simulator stop | 1,826,478 | 1,826,478 | 0 | 0 | 0 |

Each total includes 2 quarantined messages.

### A reading sent twice

One message was read from partition 0 and sent again with the console
producer. The check then reported `event_ids sent twice: 1` and no offset
written twice: two messages on the topic, two rows in the lake.

### A reading sent late

With the simulator stopped, one message was read from partition 0 and sent
again with a new `event_id` and a `recorded_at` 120 minutes in the past, the
longest delay the simulator uses.

| | On topic | In lake | Missing | Extra | Offsets twice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before | 1,827,528 | 1,827,528 | 0 | 0 | 0 |
| After | 1,827,529 | 1,827,529 | 0 | 0 | 0 |

Both checks reported `PASS`, and the quarantine held 2 messages.

With `--late-since`, the check also reported `late readings in lake: 1` and
`longest delay (minutes): 120`.

## Errors in the log that are expected

- After a stop: `FileFormatWriter: Aborting job`, from the interrupted write.
- After a Spark restart: `Lost executor` and `FetchFailed`. Spark computes the
  lost stage again.
- While Kafka is down: `FOREACH_BATCH_USER_FUNCTION_ERROR`. Kafka is read
  inside `write_batch`, so a Kafka failure is reported there.

## What would still break it

| Cause | Effect |
| --- | --- |
| Checkpoint deleted | The topic is read again. The merge skips published messages, so this is slow but safe while the code and the topic are unchanged |
| Parsing changed, then messages replayed | A message that moves between `raw/` and `quarantine/`, or to another date, is left in both places |
| Columns of the lake files changed | The merge with old files fails until they are rewritten |
| Topic created again, checkpoint kept | The job fails if the new offsets are lower. If they already passed the old ones, the first messages are skipped without an error |
| Kafka loses messages the checkpoint covers | `failOnDataLoss` stops the job |
| Power loss on the host | With one broker and no replica, acknowledged messages can be lost |
| Two copies of the job | They replace each other's day files and clear each other's staging folder. Also check for orphan containers left by a renamed service |
| Lake volume lost or files deleted, checkpoint kept | Those messages are not read again. Delete the checkpoint too |

Changing the topic name or the checkpoint location counts as a changed query.
Use a new checkpoint and decide first what happens to the published files.

## Limits outside the lake

A killed simulator loses the late readings it was still holding in memory.
They never reach the topic, so the lake cannot contain them. A stopped
simulator sends them before it exits.
