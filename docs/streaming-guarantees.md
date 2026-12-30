# What the readings stream survives

The stream copies every message on the `sensor-readings` topic into the lake
exactly once, also when something is stopped or killed in the middle of a batch.
This page explains why, how it was tested, and what would still break it.

The job is in `etl/ingestion/`, and the layout of the lake in
[data-lake.md](data-lake.md).

## Why nothing is lost or stored twice

Three things are needed together:

1. **A source that can send the same messages again.** Kafka keeps every message,
   because the topic has no retention limit, and a message never changes its
   partition and offset.
2. **A checkpoint** that remembers how far the stream got.
3. **A write that can be repeated.** Spark only promises to run a batch at least
   once, so the second write must not add anything.

### What the checkpoint holds

It is in `urban-green-control/checkpoints/sensor_readings/stream/`.

| Folder or file | What is in it |
| --- | --- |
| `offsets/` | One file per batch, written before the batch starts: up to which offset of each partition it reads |
| `commits/` | One file per batch, written after the batch is done |
| `sources/` | Where the first batch started |
| `metadata` | The identifier of the query |

After a restart Spark looks for a batch that is in `offsets/` but not in
`commits/`. It runs that batch again with exactly the same messages.

### Why a repeated batch adds nothing

A batch reads the files of the days it touches, adds its messages and keeps each
message once. A message is known by its topic, partition, offset, Kafka timestamp
and payload. The new file is then copied over the old one, so a day is either the
old file or the new one, never half of it.

A reading that was sent twice is two messages with different offsets. Both stay
in the lake, and the warehouse removes the second one.

### Why there is no `_spark_metadata`

Spark's own file sink gets the same guarantee in another way. It never changes
files, it lists the good ones in a `_spark_metadata` folder. A tool that doesn't
know the folder also reads the files of failed batches. Our job doesn't use that
sink, so every file in `raw/` is good and any tool can read it.

## How it was tested

`etl/ingestion/check_lake.py` compares the topic with the lake, message by
message. It fails if a processed message is missing, stored twice, changed or in
the wrong day.

`etl/ingestion/break_stream.sh` empties the lake, starts the stream from the
beginning, breaks one service in the middle of a batch, brings it back after 20
seconds, waits for the stream to catch up and runs the check. The lake has to be
empty at the start, or an older copy could hide a lost message.

| Service | How | Readings | Missing | Twice |
| --- | --- | ---: | ---: | ---: |
| none, first start with the whole history | | 1,710,948 | 0 | 0 |
| `spark-sensor-stream` | `stop` | 1,712,525 | 0 | 0 |
| `spark-sensor-stream` | `kill` | 1,713,041 | 0 | 0 |
| `spark-worker` | `stop` | 1,713,558 | 0 | 0 |
| `spark-worker` | `kill` | 1,713,560 | 0 | 0 |
| `spark-master` | `stop` | 1,717,801 | 0 | 0 |
| `spark-master` | `kill` | 1,718,322 | 0 | 0 |
| `kafka-broker` | `stop` | 1,716,193 | 0 | 0 |
| `kafka-broker` | `kill` | 1,716,713 | 0 | 0 |
| `sensor-simulator` | `stop` | 1,716,753 | 0 | 0 |
| `sensor-simulator` | `kill` | 1,717,278 | 0 | 0 |

Two messages were in quarantine in every round. The number of readings grows
because the simulator keeps sending.

### The gap this found

At first the stream did not survive a restart of `spark-master`. The new master
didn't know the running application and stopped its executor, and the
application waited for a master that had never heard of it. Nothing was lost, but
nothing arrived either. The container stayed up, without an error, and the stream
had not recovered after 20 minutes.

The master now writes the workers and applications it knows to a volume
(`spark.deploy.recoveryMode=FILESYSTEM`) and reads them when it starts. The price
is that a restart of the whole cluster can take up to a minute longer, because
the master first waits for the old ones to answer.

### Late readings and readings sent twice

- The simulator holds a late reading back for up to 120 minutes. Readings that
  came 120 minutes late are in the lake, in the day they were taken.
- After a night with the computer asleep, 597 readings arrived within one minute,
  up to 1,234 minutes late. They are in the lake too.
- One reading was sent three more times by hand. All four messages are in the
  lake.

## What would still break it

| What happens | What it does |
| --- | --- |
| The checkpoint is deleted | The stream reads the whole topic again. Nothing is stored twice, because the messages in the lake are recognized. With a sink that only appends, everything would be there twice |
| The topic is deleted and filled again | The checkpoint points to messages that don't exist, and the job stops with an error. With a new checkpoint it works, but the same readings are now new messages and are stored a second time. Empty the lake too |
| The topic gets a retention limit | Messages that expire while the stream is down are lost |
| The query reads another topic with the same checkpoint | Spark doesn't allow it. A new source needs a new checkpoint |
| The rules for a valid message change | Batches that are done stay as they are. If the topic is read again, a message can end up both in `raw/` and in `quarantine/`. Empty both first |
| What identifies a message changes | A repeated batch no longer recognizes what is stored |
| Two copies of the job run | They replace each other's files, and readings disappear |
| The disk of Kafka or MinIO is lost | There is one broker and one MinIO, so there is no second copy |

A reading that never reaches Kafka is outside of these guarantees. When the
simulator is killed, it loses the late readings it was holding back, like a real
device without power.

Not tested: a power cut of the whole machine, and a full disk.
