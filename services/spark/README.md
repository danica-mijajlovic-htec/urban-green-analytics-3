# Spark

Spark is the engine that processes the data of the platform. Kafka brings the readings, MinIO
stores the files, and Spark reads them, works on them and writes the result back. It stores
nothing itself.

## How Spark runs a job

Think of a kitchen that gets an order too big for one cook.

**Driver.** The head cook. It runs our Python program, makes the plan and tells the others what
to do. It runs in the container that sends the job.

**Master.** The shift manager. It knows how many places are free and gives some of them to a job.
It does no cooking and never sees the data.

**Worker.** The room with the stoves. We have one.

**Executor.** The cook. It is started on the worker for one job, does the real work and stops
when the job is done.

**Partition.** Spark cuts the data into pieces so that several can be worked on at once. A piece
is a partition. It has nothing to do with the partitions of a Kafka topic or the `date=` folders
of the lake.

**Task.** The work on one partition. Four partitions mean four tasks.

**Lazy evaluation.** `filter`, `select` and `groupBy` do nothing when they are called. Spark only
notes them in a plan. The work starts with an action, which is something that needs a result,
such as `write` or `count`. Because Spark sees the whole plan first, it can skip what is not
needed.

**Job.** What an action starts.

**Shuffle.** Counting the readings of one sensor needs all of its readings in one place, but they
are spread over the partitions. So the tasks exchange data: they write it to disk, send it over
the network and read it again. That makes a shuffle the expensive part of a job. `groupBy` and
joins need one, `filter` and `select` don't.

**Stage.** The part of a job between two shuffles. Inside a stage every task works alone.

### The test job as an example

`etl/check_lake.py` makes one day of readings, writes them to the lake, reads them back and
compares. This is what the history server shows for it.

**1. Write the readings to the lake.** `spark.range` was told to make 4 partitions, so the job
has one stage with 4 tasks. The job has 2 cores, so two tasks run first and the other two after
them. There is no shuffle, because each task writes its own piece. That is why there are 4
Parquet files in the lake.

The small job with 1 task under the same name writes nothing. It is Spark looking up the
columns of the files when `spark.read` is called.

**2. Count the readings of each sensor.** The files are read in 2 tasks. Then comes a shuffle,
because the readings of a sensor are in more than one file, and a new stage adds them up. The
shuffle is small, about 30 KB. Each task first counts its own readings, so it sends one number
per sensor instead of 75,600 readings.

**3. Compare with what was written.** Here every row has to meet its copy, so all the rows go
through the shuffle. It is about 2 MB, much more than in step 2.

Two things look strange on that page:

- One action shows up as several jobs. Spark runs the plan in steps and looks at the size of
  each result before it plans the next step.
- Some stages are marked as skipped. Their result already exists from an earlier job, so Spark
  uses it again.

## The cluster

```
docker compose up -d
```

| Service | What it does | Web page |
| --- | --- | --- |
| `spark-master` | Gives cores and memory to jobs | http://localhost:8090 |
| `spark-worker` | Runs the executors | http://localhost:8091 |
| `spark-history-server` | Keeps the pages of finished jobs | http://localhost:8092 |
| `spark-job-submit` | Sends one job and goes away. It does not start on `up`. | |

The worker may use 4 cores and 4 GB. Change it with `SPARK_WORKER_CORES` and
`SPARK_WORKER_MEMORY` in `.env`. One job takes 2 cores and an executor of 1.5 GB, so two jobs
can run at the same time. The ports are open only to your own machine, and 8080 is left for
Airflow.

`spark-defaults.conf` holds the settings of every job. After a change, build the image again
with `docker compose up -d --build`.

### The jars

They are added when the image is built, so a job never downloads anything.

| Jar | What it is for |
| --- | --- |
| `spark-sql-kafka-0-10_2.13` 4.0.2 | Reads Kafka from Spark |
| `spark-token-provider-kafka-0-10_2.13` 4.0.2 | Needed by the Kafka connector |
| `kafka-clients` 3.9.0 | The Kafka client |
| `commons-pool2` 2.12.1 | Needed by the Kafka connector |
| `hadoop-aws` 3.4.1 | S3A, which lets Spark read and write the lake |
| `bundle` 2.29.52 | The AWS SDK that S3A uses |
| `spark-hadoop-cloud_2.13` 4.0.2 | Connects Spark to the S3A committers |

### The lake

Spark reaches MinIO at `http://minio-data-lake:9000`, with the bucket in the path and not in the
host name. It uses the key of the streaming job, `STREAMING_LAKE_ACCESS_KEY` and
`STREAMING_LAKE_SECRET_KEY`. Only `spark-job-submit` gets the key from `.env`. The driver passes it
to the executors while the job runs.

**Committer.** Spark normally writes to a temporary folder and renames it at the end. In an
object store a rename copies every file, which is slow, and if it fails halfway the result is
incomplete. The magic committer of S3A uploads files straight to their final place and makes
them visible only when the job succeeds. It needs the right to delete, because it cleans up its
own notes. The streaming key has that right only in `urban-green-control`, so jobs write there
first.

## Sending a job

Every job is started the same way, from the root of the repository:

```
docker compose run --rm spark-job-submit etl/check_lake.py
```

The folder `etl/` is visible in the container, so a changed job does not need a new image. We
send jobs from their own container and not from the master, so a job doesn't depend on the
master's container and only the job gets the key of the lake.

The test job ends with `The lake returned the same rows.` and exits with 0, or with 1 if
something is wrong. It writes to `staging/sensor_readings/check_lake` in `urban-green-control`,
and a second run replaces the first.

Jobs run on Python 3.10, older than the rest of the project. Ruff checks `etl/` against it. For
code completion in your editor, run `uv sync --group etl`.

## Logs and web pages

- **A finished job:** http://localhost:8092. It appears a few seconds after the job ends.
- **The driver:** in the terminal where the job was started. Add `-T` after `--rm` and
  `2> job.log` at the end to keep the log in a file and see only the result.
- **The executors:** on the page of the worker, http://localhost:8091, under `stdout` and
  `stderr`.
- **The services:** `docker compose logs spark-master` or `docker compose logs spark-worker`.
