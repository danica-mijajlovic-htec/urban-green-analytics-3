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

## How it was shown

`etl/jobs/check_lake.py` compares every message on the topic, up to the last finished batch, with the lake. The results below are from 2026-12-30.

### Results

Except for the simulator, each run started with an empty lake and checkpoint, so it was also a first start with the whole history at once. The service was broken a few batches in, with batch 4 started and batch 3 the last finished one. That can't be read while MinIO is down.

| Stopped | Method | Messages checked | Missing | Twice |
|---|---|---|---|---|
| Streaming job | kill / stop | 1,747,169 / 1,747,689 | 0 | 0 |
| Spark master and worker | kill / stop | 1,748,734 / 1,749,258 | 0 | 0 |
| Kafka | kill / stop | 1,750,295 / 1,750,821 | 0 | 0 |
| Spark worker | kill / stop | 1,751,346 / 1,752,396 | 0 | 0 |
| MinIO | kill / stop | 1,753,449 / 1,753,977 | 0 | 0 |
| Simulator | kill / stop | 1,744,553 / 1,745,606 | 0 | 0 |

No message was changed or filed under the wrong day in the first five rows. The simulator runs kept the lake and used an earlier version of the check, which counted only missing and twice.

Before the master saved its applications, killing Spark left the job stuck at batch 3 with 1,337,717 messages missing.

### Restarts

These commands delete the lake and the checkpoint on your machine.

```bash
MC='mc alias set admin http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null'
BASE=admin/urban-green-control/checkpoints/sensor_readings/stream
LAKE=admin/urban-green-lake
last() { docker compose exec -T minio-data-lake sh -c "$MC; mc ls $BASE/$1/" | awk '{print $NF}' | sort -n | tail -1; }
check() { docker compose run --rm -T --no-deps -e PYTHONPATH=/opt/etl/ingestion spark-sensor-stream /opt/spark/bin/spark-submit --conf spark.cores.max=1 /opt/etl/jobs/check_lake.py; }
reset() { docker compose stop spark-sensor-stream; docker compose exec -T minio-data-lake sh -c "$MC; mc rm --recursive --force $BASE/ $LAKE/raw/kafka/sensor_readings/ $LAKE/quarantine/kafka/sensor_readings/" >/dev/null; docker compose start spark-sensor-stream; until [ "$(last commits)" -ge 3 ] 2>/dev/null; do sleep 2; done; }
caughtup() { prev=-1; while n=$(last commits); [ "$n" != "$prev" ]; do prev=$n; sleep 60; done; }
```

Job, Spark, Kafka and MinIO:

```bash
for target in spark-sensor-stream "spark-master spark-worker" kafka-broker spark-worker minio-data-lake; do
  for action in kill stop; do
    reset
    docker compose $action $target
    echo "offsets: $(last offsets)  commits: $(last commits)"
    sleep 180
    docker compose start $target
    sleep 120
    caughtup
    check
  done
done
```

Simulator:

```bash
for action in kill stop; do
  docker compose $action sensor-simulator
  sleep 180
  docker compose start sensor-simulator
  sleep 960
  check
done
```

A recreated master, after which the job also continued:

```bash
reset
docker compose up -d --no-deps --force-recreate spark-master
sleep 120
caughtup
check
```

### The same reading sent twice

```bash
LINE=$(docker compose exec -T kafka-broker /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:9092 --topic sensor-readings --partition 0 --offset 0 --max-messages 1 --property print.key=true 2>/dev/null | tail -n 1)
echo "$LINE" | docker compose exec -T kafka-broker /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server kafka:9092 --topic sensor-readings --property parse.key=true
```

After the next batch:

```bash
query() { docker compose run --rm -T --no-deps spark-sensor-stream sh -c 'cat > /tmp/q.py && /opt/spark/bin/spark-submit /tmp/q.py 2>/dev/null'; }

query <<'EOF'
from pyspark.sql import SparkSession

spark = SparkSession.builder.config("spark.cores.max", "1").getOrCreate()
rows = spark.read.parquet("s3a://urban-green-lake/raw/kafka/sensor_readings/recorded_date=2020-01-02/readings.parquet")
rows.where(rows.event_id == "e6f934c3-9ed3-5df7-bda2-1d220284c680").select("event_id", "partition", "offset", "kafka_timestamp").show(truncate=False)
EOF
```

Both messages were in the lake:

| event_id | partition | offset | kafka_timestamp (UTC) |
|---|---|---|---|
| e6f934c3-9ed3-5df7-bda2-1d220284c680 | 0 | 0 | 2026-12-25 13:16:11 |
| e6f934c3-9ed3-5df7-bda2-1d220284c680 | 2 | 608777 | 2026-12-30 17:19:57 |

### Late readings

```bash
query <<'EOF'
from pyspark.sql import SparkSession
from pyspark.sql import functions as sf

spark = SparkSession.builder.config("spark.cores.max", "1").getOrCreate()
rows = spark.read.parquet("s3a://urban-green-lake/raw/kafka/sensor_readings/recorded_date=2026-12-30/readings.parquet")
rows = rows.where(sf.col("recorded_at") >= sf.unix_timestamp(sf.lit("2026-12-30 10:00:00")))
late = (sf.unix_timestamp("kafka_timestamp") - sf.col("recorded_at")) / 60
minutes = sf.floor(late / 30) * 30
rows.where(late > 1).groupBy(minutes.alias("late_from_minutes")).agg(sf.count("*").alias("readings"), sf.round(sf.max(late), 1).alias("latest")).orderBy("late_from_minutes").show()
EOF
```

Readings in the lake recorded from 10:00 UTC, by how long they took to reach Kafka:

| Minutes late, from | Readings | Latest |
|---|---|---|
| 0 | 1627 | 29.0 |
| 30 | 1081 | 59.0 |
| 60 | 39 | 89.0 |
| 90 | 38 | 119.1 |
| 120 | 12 | 130.4 |
| 150 | 1 | 160.4 |

The simulator delays readings by at most 120 minutes. The large counts and the rows above 120 most likely also include rounds it sent after pauses.
```

## What would break it

- **Lake files are deleted but the checkpoint is kept.** They aren't read again.
- **The checkpoint is deleted.** The topic is read again from the start. Nothing is duplicated, because the merge skips messages already in the lake. With the file sink, everything would be written again. If the output is deleted too, it's rebuilt from the topic.
- **The topic is recreated.** Offsets start over, so the checkpoint no longer fits. Delete it, or messages may be skipped.
- **The query is changed.** A different source topic or an added aggregation doesn't fit the old checkpoint. A parsing change deployed over an interrupted batch can leave a message in both `raw` and `quarantine`.
- **Two copies of the job run at once.** They can overwrite each other's files.
- **The Kafka disk is lost.** There is one broker and no replica.

Readings the simulator was still holding back when it was killed never reach the topic, so the pipeline can't recover them.
