# Restarting the sensor stream

## What the checkpoint holds

It's in `s3a://urban-green-control/checkpoints/sensor_readings/stream/`.

- `offsets/N`: how far in Kafka batch N reads, written before the batch runs, with some Spark settings such as the number of shuffle partitions.
- `commits/N`: written after batch N is in the lake.
- `metadata` and `sources/`: the query's ID and where it first started reading.

A batch with offsets and no commit was interrupted. It runs again, with the same offsets, on the next start.

## Guarantee

Every message on the topic is in `raw` or `quarantine` exactly once, counted by its partition and offset. This rests on three things:

- Kafka can send the same messages again, because the topic keeps them forever.
- The checkpoint records which batches are done.
- A batch is merged into the lake by Kafka position, so running it twice adds nothing.

A reading that was sent to the topic twice is two messages, and both are kept. A late reading is filed under the day it was taken.

## The file sink's log

With Spark's file sink, exactly-once comes from two logs. The checkpoint says which offsets each batch reads, and `_spark_metadata` in the output folder lists the files each finished batch wrote. A batch already listed isn't written again, and Spark ignores unlisted files left by a failed one. Other tools may not, and would read those leftovers as data.

This job uses `foreachBatch`, which has no such log and by itself gives only at least once. The merge by Kafka position makes a rerun harmless. Files are built in a staging folder and then copied into the lake, so other tools can read the lake folders directly. Until an interrupted batch has run again, some dates may have its rows and others not.

## What it survives

Each was stopped with `docker compose stop` and with `kill`.

| Service | What happens |
|---|---|
| Streaming job | The interrupted batch runs again after `docker compose start`. |
| Spark master and worker together, and the worker alone | The job waits and reconnects. |
| Kafka | The job may fail. Docker restarts it until Kafka is back. |
| MinIO | The job continues once MinIO is back. |
| Simulator | It carries on from the last reading on the topic. |

The master saves its running applications on the `spark-master_data` volume. Without this, a restarted master forgets the job, which then waits forever while its container looks healthy.

Each case was checked with `etl/jobs/check_lake.py`, which compares every message up to the last finished batch with the lake.

To run it:

```bash
docker compose run --rm -T --no-deps -e PYTHONPATH=/opt/etl/ingestion spark-sensor-stream /opt/spark/bin/spark-submit --conf spark.cores.max=1 /opt/etl/jobs/check_lake.py
```

## What would break it

- **Lake files are deleted but the checkpoint is kept.** They aren't read again.
- **The checkpoint is deleted.** The topic is read again from the start. Nothing is duplicated, because the merge skips messages already in the lake. With the file sink, everything would be written again. If the output is deleted too, it's rebuilt from the topic.
- **The topic is recreated.** Offsets start over, so the checkpoint no longer fits. Delete it, or messages may be skipped.
- **The query is changed.** A different source topic or an added aggregation doesn't fit the old checkpoint. A parsing change deployed over an interrupted batch can leave a message in both `raw` and `quarantine`.
- **Two copies of the job run at once.** They can overwrite each other's files.
- **The Kafka disk is lost.** There is one broker and no replica.

Readings the simulator was still holding back when it was killed never reach the topic, so the pipeline can't recover them.
