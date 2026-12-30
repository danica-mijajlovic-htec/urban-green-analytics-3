# How the sensor stream survives failures

The `spark-sensor-stream` job copies every message on the `sensor-readings` topic to the lake exactly
once. This page says why that holds, how it was tested, and what would still break it.

## What the checkpoint holds

The checkpoint is in `urban-green-control/checkpoints/sensor_readings/stream/`:

| Folder | What it holds |
| --- | --- |
| `offsets/` | The plan of each batch: which offsets it reads from each partition. Written before the batch |
| `commits/` | A note that the batch is finished. Written after it |
| `sources/` | The offsets from which the first start began |
| `metadata` | The ID of the query |

A batch with a plan and no commit was interrupted. On the next start Spark runs it again, with the same
offsets.

## What is guaranteed, and why

**Every message on the topic is in the lake exactly once**, either in `raw/` or in `quarantine/`. It takes
three things:

1. **Kafka keeps messages after they are read**, so a batch can be read again.
2. **The checkpoint moves last**, so an unfinished batch is always repeated. On its own this could write a
   message twice.
3. **The job matches messages by their place in Kafka** (topic, partition, offset, time and payload). A
   repeated batch finds its messages already in the day's file and adds nothing.

Each day's file is replaced in one step, so readers see the old or the new file, never half of one. A batch
replaces several files one after another, so for a moment some days can be newer than others.

A reading that is sent to the topic twice is two messages, so it is in the lake twice. The warehouse removes
the duplicate, by `event_id`.

The job doesn't use Spark's file sink, so there is no `_spark_metadata` folder. Any tool can read the files.

## How it was tested

Before each Spark and Kafka test, 100,000 old messages were sent to the topic again, to make a batch that
takes a while. The service was stopped or killed once the checkpoint had a plan without a commit, and
started again. Then `etl/ingestion/check_lake.py` compared the whole topic with the lake.

| What failed | How | Lost | More than once | Recovered by itself |
| --- | --- | ---: | ---: | --- |
| `spark-sensor-stream` | stop, kill | 0 | 0 | Yes, in about 2 minutes |
| `spark-worker` | stop, kill | 0 | 0 | Yes, in about 2 minutes |
| `spark-master` | stop, kill | 0 | 0 | Yes, in about 2 minutes, after the fix below |
| `kafka-broker` | stop, kill | 0 | 0 | Yes, in 2 to 5 minutes |
| `sensor-simulator` | stop, kill | 0 | 0 | Yes. It carries on from the newest readings on the topic |

What `check_lake.py` printed after each test. The topic grows, because every test sends more messages:

| After | On the topic | In the lake once | Waiting | Lost | More than once | Changed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First start, empty lake | 1,822,239 | 1,821,721 | 518 | 0 | 0 | 0 |
| kill `spark-sensor-stream` | 1,923,289 | 1,923,289 | 0 | 0 | 0 | 0 |
| stop `spark-sensor-stream` | 2,023,815 | 2,023,815 | 0 | 0 | 0 | 0 |
| stop `spark-worker` | 2,124,339 | 2,124,339 | 0 | 0 | 0 | 0 |
| kill `spark-worker` | 2,224,341 | 2,224,341 | 0 | 0 | 0 | 0 |
| stop `spark-master`, before the fix | 2,325,391 | 2,224,341 | 101,050 | 0 | 0 | 0 |
| kill `spark-master`, before the fix | 2,425,921 | 2,224,341 | 201,580 | 0 | 0 | 0 |
| stop `kafka-broker` | 2,526,449 | 2,526,448 | 1 | 0 | 0 | 0 |
| stop `spark-master`, after the fix | 2,626,976 | 2,626,976 | 0 | 0 | 0 | 0 |
| kill `spark-master`, after the fix | 2,727,320 | 2,726,979 | 341 | 0 | 0 | 0 |
| kill `kafka-broker` | 2,827,506 | 2,827,503 | 3 | 0 | 0 | 0 |
| Most of the history sent again | 4,228,281 | 4,228,281 | 0 | 0 | 0 | 0 |
| stop `sensor-simulator` | 4,229,855 | 4,229,855 | 0 | 0 | 0 | 0 |
| kill `sensor-simulator` | 4,230,377 | 4,230,377 | 0 | 0 | 0 | 0 |

`Waiting` counts messages that arrived after the last batch. Every check compares the whole topic, so the later
rows with 0 waiting cover those messages too.

The first check after killing `kafka-broker` ran during a batch and showed 1 lost message. The numbers above
are from the next check, a few minutes later. The check then compared up to the newest message in the lake. It
now compares up to the last finished batch, so this can't happen. The master and the worker were tested one at a
time, not both at once.

Other cases:

- **First start:** the lake and the checkpoint were empty, and all 1.8 million messages arrived.
- **History while running:** the simulator sent most of its history again, about 1.2 million messages,
  while the job was already running. After it, all 4,228,281 messages on the topic were in the lake exactly once.
- **Sent twice:** the messages sent again were stored again, as messages of their own. One reading that was
  sent again 11 times is in the lake 12 times, each time with its own offset.
- **Late readings:** the simulator holds back 1% of the readings (`SIMULATOR_LATE_RATE` at its default of
  0.01) for up to 120 minutes. The second table below counts the late readings since December 26: those held
  back, including some close to the 120 minutes, and those sent after the simulator was paused. Some that were
  held back came even later than 120 minutes, probably because of such a pause. All of them are in the lake,
  under the day on which they were taken.

### The gap that was found

After a restart of `spark-master` the job lost nothing, but it hung: after 10 minutes the batch was still
unfinished. The master kept its list of running jobs only in memory, so it no longer knew the job. It now
keeps the list in the `spark-master_data` volume, and the job carries on by itself.

## Check it yourself

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit \
  /opt/etl/ingestion/check_lake.py 2>/dev/null
```

- `waiting`: newer than the last finished batch, even if a batch is writing it now. The next check covers it.
- `lost`: skipped. This must be 0.
- `more than once`: stored twice. This must be 0.

It reads from the checkpoint where the last finished batch ends, and compares only up to there. So it can run at
any time, and a 0 can be trusted. If a batch replaces a file while the check is reading it, the check may stop
with an error instead of a result. Then run it again.

### Repeated and late readings

```bash
docker compose exec -T spark-master bash -c \
  'cat > /tmp/q.py && /opt/spark/bin/spark-submit --conf spark.cores.max=1 /tmp/q.py 2>/dev/null' <<'EOF'
import sys

sys.path.insert(0, "/opt/etl/ingestion")
from pyspark.sql import SparkSession
from stream import s3_client

spark = SparkSession.builder.getOrCreate()
bucket, root = "urban-green-lake", "raw/kafka/sensor_readings/recorded_date="

# Every copy of the first reading on partition 0.
day = spark.read.parquet(f"s3a://{bucket}/{root}2020-01-02/readings.parquet")
first = day.where("partition = 0").orderBy("offset").first()["event_id"]
day.where(day.event_id == first).orderBy("kafka_timestamp").select(
    "event_id", "partition", "offset", "kafka_timestamp"
).show(30, False)

# Readings since December 26 that reached Kafka late, the first time they were sent.
# If most of a round was on time, the late ones were held back. If not, there was a pause.
listed = s3_client(spark).list_objects_v2(Bucket=bucket, Prefix=f"{root}2026-12-")
keys = [f["Key"] for f in listed["Contents"] if f["Key"] >= f"{root}2026-12-26"]
spark.read.parquet(*[f"s3a://{bucket}/{k}" for k in keys]).createOrReplaceTempView("readings")
spark.sql("""
    WITH arrived AS (
        SELECT event_id, recorded_at,
               (unix_timestamp(min(kafka_timestamp)) - recorded_at) / 60 AS late,
               to_date(timestamp_seconds(recorded_at)) < to_date(min(kafka_timestamp)) AS next_day
        FROM readings GROUP BY event_id, recorded_at
    ), rounds AS (
        SELECT *, avg(IF(late < 5, 1, 0)) OVER (PARTITION BY recorded_at) > 0.5 AS on_time
        FROM arrived
    )
    SELECT IF(on_time, 'held back', 'sent after a pause') AS why, count(*) AS readings,
           count_if(late <= 120) AS up_to_120, count_if(late BETWEEN 110 AND 120) AS from_110_to_120,
           round(max(late), 1) AS latest, count_if(next_day) AS arrived_the_next_day
    FROM rounds WHERE late >= 5 GROUP BY 1 ORDER BY 1
""").show(50, False)
EOF
```

The same reading 12 times, each time with its own offset:

```text
+------------------------------------+---------+------+-----------------------+
|event_id                            |partition|offset|kafka_timestamp        |
+------------------------------------+---------+------+-----------------------+
|e6f934c3-9ed3-5df7-bda2-1d220284c680|0        |0     |2026-12-25 10:54:12.851|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|2        |632077|2026-12-30 11:35:39.562|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|2        |665486|2026-12-30 11:42:31.837|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|2        |698755|2026-12-30 11:48:04.313|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|0        |732201|2026-12-30 11:53:44.736|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|2        |763429|2026-12-30 11:59:05.744|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|0        |801235|2026-12-30 12:12:49.984|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|1        |761376|2026-12-30 12:26:41.568|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|1        |794175|2026-12-30 12:41:36.502|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|2        |897237|2026-12-30 12:46:48.114|
|e6f934c3-9ed3-5df7-bda2-1d220284c680|0        |933589|2026-12-30 12:51:45.69 |
|e6f934c3-9ed3-5df7-bda2-1d220284c680|2        |965590|2026-12-30 13:03:53.893|
+------------------------------------+---------+------+-----------------------+
```

The late readings, in minutes:

```text
+------------------+--------+---------+---------------+------+--------------------+
|why               |readings|up_to_120|from_110_to_120|latest|arrived_the_next_day|
+------------------+--------+---------+---------------+------+--------------------+
|held back         |508     |425      |34             |297.4 |21                  |
|sent after a pause|292425  |42000    |3157           |2601.0|117081              |
+------------------+--------+---------+---------------+------+--------------------+
```

## Repeat a test

```bash
# Send 100,000 old messages again, to get a batch that takes a while.
docker compose stop spark-sensor-stream
docker compose exec -T kafka-broker bash -c '
  cd /opt/kafka/bin
  ./kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic sensor-readings \
    --partition 0 --offset 0 --max-messages 100000 2>/dev/null |
  ./kafka-console-producer.sh --bootstrap-server localhost:9092 --topic sensor-readings'
docker compose start spark-sensor-stream

# Wait until the newest number in offsets/ isn't in commits/ yet, then break something.
docker compose kill spark-worker
docker compose start spark-worker
```

Then run the check above.

### Reset before another run

Every repeat leaves 100,000 more messages on the topic and in the lake. These steps go back to a clean state.
They permanently delete the sensor topic, its data in the lake and the checkpoint. Other topics and datasets
stay.

Stop the simulator and the stream, and delete the topic:

```bash
docker compose stop sensor-simulator spark-sensor-stream
docker compose exec -T kafka-broker /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --delete --topic sensor-readings
```

Delete the data and the checkpoint together. This needs the MinIO root key, because the stream's own key can't
delete data in the lake:

```bash
docker compose exec -T minio-data-lake sh -c '
  mc alias set lake http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
  for folder in urban-green-lake/raw/kafka/sensor_readings \
                urban-green-lake/quarantine/kafka/sensor_readings \
                urban-green-control/checkpoints/sensor_readings \
                urban-green-control/staging/sensor_readings; do
    mc rm --recursive --force "lake/$folder/" >/dev/null
    echo "$folder: $(mc ls --recursive "lake/$folder/" | wc -l) files left"
  done'
```

Every folder must have 0 files left. Then start again, the simulator first:

```bash
# This creates the topic again and sends the history.
docker compose up -d sensor-simulator
# Repeat this until the numbers stop growing, at about 1.5 million in total.
docker compose exec -T kafka-broker /opt/kafka/bin/kafka-get-offsets.sh \
  --bootstrap-server localhost:9092 --topic sensor-readings
# Best only now, or the stream reads part of the history in small steps, 5 minutes apart.
docker compose up -d spark-sensor-stream
```

Then run the check above.

## What would still break it

| What | What happens |
| --- | --- |
| Kafka deletes messages before they are read | They are gone. The job stops with an error and doesn't skip them silently |
| The topic is deleted and created again | Its offsets start from 0 and no longer match the checkpoint. Follow the reset above |
| Files in the lake are deleted, but the checkpoint isn't | The job doesn't read those messages again. Delete both or neither |
| The checkpoint is deleted, but the files aren't | The whole topic is read again. This job recognises the messages it has, but one that only adds files would store everything twice |
| A column is renamed while old files remain | The batch fails and repeats until it's fixed. This happened with a quarantine file from an older version. Nothing was lost |
| Two copies of the job run at once | They replace each other's files |
| The query reads another topic or another number of sources | The old checkpoint doesn't fit. Use a new one |

The guarantee starts at the topic. A reading that the simulator never sent can't be recovered here.

After sending old messages again, don't restart the simulator straight away. It looks at the last messages of
each partition to see where it stopped, finds only old ones, and sends most of its history again.
