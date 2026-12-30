# Spark

Spark is the processing engine of the platform. It runs as a small
standalone cluster: one master and one worker.

## How Spark runs a job

### The parts

- **Driver**: the process that runs our Python program. It builds the
  execution plan, splits it into tasks and sends them to executors.
- **Master**: keeps track of the resources of the cluster and grants
  them to applications. It does not process data or schedule tasks.
- **Worker**: a daemon that offers cores and memory and starts
  executors when the master asks for them.
- **Executor**: a JVM process on a worker that runs tasks and keeps
  data. Each application gets its own executors.

### The words

- **Partition**: one slice of a dataset.
- **Task**: the work of one stage on one partition. One core runs one
  task at a time.
- **Transformation** (`filter`, `withColumn`, `groupBy`): describes a
  new dataset. It is **lazy**: nothing is computed yet, which lets
  Spark optimize the whole plan at once.
- **Action** (`count`, `show`, `write`): asks for a result and makes
  Spark run the plan.
- **Job**: the work started by an action. One action can start several
  jobs.
- **Stage**: a part of a job that needs no data exchange between
  executors. A shuffle is the border between two stages.
- **Shuffle**: redistribution of rows between partitions, for example
  so that all rows of one sensor end up together. It is expensive
  because data is serialized, written to disk and sent over the
  network.

### Example: the test job

`etl/jobs/smoke_test.py` got one executor with 2 cores and 1 GB, so
at most 2 tasks ran at the same time. Creating the DataFrame with
`range` and `withColumn` started no job, because both are lazy. The
whole run showed 10 jobs in the web UI:

| Jobs | Code                  | What happened                     |
|------|-----------------------|-----------------------------------|
| 0    | `write.parquet`       | 1 stage, 4 tasks, one per         |
|      |                       | partition, 4 Parquet files        |
| 1    | `read.parquet`        | 1 task that reads the schema      |
| 2, 3 | `back.count()`        | 2 tasks count, shuffle, 1 task    |
|      |                       | adds up                           |
| 4, 5 | `df.count()`          | 4 tasks count, shuffle, 1 task    |
|      |                       | adds up                           |
| 6, 7 | `exceptAll().isEmpty()` | 6 tasks (4 from `df`, 2 from    |
|      |                       | `back`), then two shuffles        |
| 8, 9 | `groupBy().show()`    | 2 tasks count per sensor,         |
|      |                       | shuffle, 1 task finishes          |

Things worth noticing:

- **Reading gave 2 partitions, not 4.** The files are small (about
  110 KB each), so Spark packed two of them into one partition.
- **Skipped stages.** Adaptive Query Execution (AQE) runs a shuffle
  stage as its own job, looks at the size of its output and then
  plans the rest. The next job lists that stage as skipped because
  its output already exists.
- **Few tasks after a shuffle.** The default is 200 shuffle
  partitions, but AQE merges small ones.
- **Partial aggregation.** Before a shuffle each task counts its own
  rows, so only partial results travel over the network.
- **The first tasks were slow** (about 4 s, later ones 0.4 s),
  because the executor had just started.

## Cluster setup

| Service        | Role   | Web UI                            |
|----------------|--------|-----------------------------------|
| `spark-master` | master | http://localhost:8081             |
| `spark-worker` | worker | http://localhost:8082             |

Both are built from `services/spark/Dockerfile`, based on
`apache/spark:4.0.2`. `etl/` is mounted read-only at `/opt/etl`, so
changing a job needs no rebuild. Port 8080 is left free for Airflow.

The worker offers 2 cores and 2 GB. Change this with
`SPARK_WORKER_CORES` and `SPARK_WORKER_MEMORY` in `.env`. The master
UI port is set by `SPARK_MASTER_UI_PORT`.

Settings shared by all jobs are in `spark-defaults.conf`.

### Access to the lake

Spark uses S3A with path-style access against MinIO. The driver gets
the key of the streaming job (`STREAMING_LAKE_ACCESS_KEY` and
`STREAMING_LAKE_SECRET_KEY` from `.env`) and passes it to the
executors. What the key may do is described in
`services/minio/README.md`.

An object store has no cheap rename, while Spark's default committer
relies on renames. We use the S3A **magic committer**: tasks upload
data as multipart uploads, and the files appear only when the job is
committed. It needs no shared file system.

## Jars

| Jar                              | Version | Why                  |
|----------------------------------|---------|----------------------|
| `spark-sql-kafka-0-10_2.13`      | 4.0.2   | Reads Kafka          |
| `spark-token-provider-kafka-0-10_2.13` | 4.0.2 | Needed by the    |
|                                  |         | Kafka connector      |
| `kafka-clients`                  | 3.9.0   | Kafka client         |
| `commons-pool2`                  | 2.12.1  | Needed by the        |
|                                  |         | Kafka connector      |
| `hadoop-aws`                     | 3.4.1   | S3A                  |
| `bundle` (AWS SDK v2)            | 2.29.52 | Used by S3A          |
| `spark-hadoop-cloud_2.13`        | 4.0.2   | Lets Parquet writes  |
|                                  |         | use S3A committers   |

All are downloaded from Maven Central when the image is built, so a
job downloads nothing when it starts.

## Submitting a job

Every job is submitted from the `spark-master` container:

```bash
docker compose exec spark-master \
  /opt/spark/bin/spark-submit /opt/etl/jobs/smoke_test.py
```

This is **client mode**: the driver runs in `spark-master` and the
executors run on the worker. Standalone clusters don't support
cluster mode for Python applications.

Add `--wait` after the script name to keep the test job, and its web
UI, alive until you press Enter.

The image runs Python 3.10, so code in `etl/` can't use newer
features.

## Logs and web UI

- **Driver log**: printed in the terminal that runs `spark-submit`.
- **Master and worker logs**: `docker compose logs spark-master` and
  `docker compose logs spark-worker`.
- **Executor logs**: in the worker UI, or in `/opt/spark/work/` in
  the worker container.
- **Application UI**: http://localhost:4040, only while the job is
  running.

## If the master restarts

The master writes the workers and applications it knows to the volume
`spark-master_data` (`spark.deploy.recoveryMode=FILESYSTEM`). Without it,
a job that is running when the master restarts loses its executors and
waits for new ones forever, without an error.

After a restart of the whole cluster the master is `RECOVERING` for up to
a minute. It waits for the old applications to answer, and starts new
ones after that.
