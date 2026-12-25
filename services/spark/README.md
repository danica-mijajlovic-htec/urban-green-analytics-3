# Spark

Spark is the platform's processing engine. It runs as a standalone cluster: one master and one worker.

## How Spark runs a job

The examples come from `etl/ingestion/lake_check.py`.

- **Driver:** runs the script, plans the work and hands it out. Here it runs in `spark-master`.
- **Executor:** a process on the worker that does the work. This job got one, with 2 cores and 1 GB.
- **Partition:** a piece of the data. The job creates 1,000 rows in 4 partitions.
- **Task:** the work on one partition. 2 cores run 2 tasks at a time, so 4 tasks run in two rounds.
- **Lazy evaluation:** `range` and `withColumn` are transformations, so they only describe the work. Nothing runs until an action such as `write` or `count`.
- **Job:** what an action starts. One action can start more than one job.
- **Stage:** a part of a job that needs no shuffle. A new stage starts at each shuffle.
- **Shuffle:** rows move between tasks so that rows with the same value meet. It is expensive because the data is written to disk and, on a real cluster, sent over the network.

One run looked like this in the web UI:

| Jobs | Code | Tasks | Shuffle |
|---|---|---|---|
| 0 | `write.parquet` | 4 | no, each task writes its own rows |
| 1 | `read.parquet` | 1 | no, reads the file structure |
| 2, 3 | `read.count()` | 2, then 1 | yes, partial counts are added up |
| 4, 5 | `written.count()` | 4, then 1 | yes |
| 6, 7 | `exceptAll` | 6, then 1 | yes, equal rows must meet |
| 8, 9 | `groupBy("sensor")` | 2, then 1 | yes, each sensor's rows must meet |

Stages shown as "skipped" reuse the result of an earlier stage.

## Setup

| Part | What it does | Web UI |
|---|---|---|
| `spark-master` | hands out work, and is where jobs are submitted | http://localhost:8081 |
| `spark-worker` | runs the executors | http://localhost:8082 |
| running job | jobs, stages and tasks | http://localhost:4040 |

The UI ports are open only to your computer. The worker's cores and memory, and the master and worker UI ports, are set in `.env` (see `.env.example`).

`spark-defaults.conf` points S3A at MinIO with path-style access and selects the magic committer, which writes to object storage without slow renames. It is copied into the image, so rebuild after changing it: `docker compose up -d --build spark-master spark-worker`.

The lake key is the streaming job's key (`STREAMING_LAKE_*` in `.env`), so jobs can reach only that job's folders.

The cluster has no authentication: any container in this project can submit a job.

## Jars

They are added when the image is built, and each download is checked against a checksum. A new version needs a new checksum.

| Jar | Version | Why |
|---|---|---|
| `spark-sql-kafka-0-10_2.13` | 4.0.2 | reads Kafka |
| `spark-token-provider-kafka-0-10_2.13` | 4.0.2 | needed by the Kafka connector |
| `kafka-clients` | 3.9.0 | Kafka client used by the connector |
| `commons-pool2` | 2.12.1 | connection pooling for the connector |
| `hadoop-aws` | 3.4.1 | S3A |
| `bundle` (AWS SDK v2) | 2.29.52 | used by S3A |
| `spark-hadoop-cloud_2.13` | 4.0.2 | connects Spark's Parquet writes to the S3A committer |

## Submitting a job

Every job is started from `spark-master`:

```bash
docker compose exec spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 /opt/spark/etl/ingestion/lake_check.py
```

`etl/` is mounted read-only, so editing a job needs no rebuild. The image has Python 3.10, so code in `etl/` cannot use newer features.

A job takes all free cores by default. A long-running job should limit itself with `--conf spark.cores.max=1`, so that other jobs can run.

## Logs

- Driver: the terminal that ran `spark-submit`.
- Master and worker: `docker compose logs spark-master spark-worker`.
- Executors: the worker's web UI, under `stderr`.

The job's web UI closes when the job ends. To study it, add `time.sleep(600)` before `spark.stop()` while testing, and remove it afterwards.
