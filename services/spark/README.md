# Spark

Spark processes the platform's data by splitting the work across workers. It runs here as a small
cluster: a master that hands out work and a worker that does it.

## How Spark runs a job

The examples come from a run of `etl/ingestion/lake_check.py`. It writes 10,000 made-up readings to
the lake, reads them back, and compares them.

- **Driver:** runs our program and decides what has to be done. Here it runs in the master's container,
  because we submit jobs from there.
- **Master:** knows the workers and gives each application its share of cores and memory.
- **Executor:** the process on the worker that does the computing. The check gets one, with 2 cores.
- **Partition:** a part of the data. The check splits its readings into 4, so that parts can be
  processed at the same time.
- **Lazy evaluation:** Spark only remembers the steps until a result is needed. Creating the readings
  started nothing. The first job in the web UI is the write.
- **Job:** the work started when a result is needed, such as a write, `show` or `count`. The check has
  10 jobs. One action can give several jobs, because Spark checks its plan again after a shuffle.
- **Stage:** a part of a job that runs without moving data between partitions. A shuffle ends one stage
  and starts the next. A stage marked `skipped` was already done by an earlier job.
- **Task:** one partition processed on one core. Writing 4 partitions took 4 tasks. With 2 cores, two
  ran at a time and the other two waited.
- **Shuffle:** rows with the same key are brought together. The average per sensor needs one: job 2
  prepares the rows and job 3 adds them up. It's the expensive part, because the data is written to
  disk and sent between executors.

## The cluster

| Service | What it does | Web UI |
|---|---|---|
| `spark-cluster-master` | Hands out the work. Jobs are submitted from here | http://localhost:8090 |
| `spark-cluster-worker` | Does the work | http://localhost:8091 |
| `spark-cluster-history` | Shows finished jobs | http://localhost:18080 |

All three run the same image with a different command. Port 8080 is left free for Airflow.

The worker has 4 cores and 4 GB. One job gets at most 2 cores and a 1.5 GB executor, so two jobs can
run at the same time and the rest of the platform keeps its share of the machine.

| File | What it does |
|---|---|
| `Dockerfile` | Adds the connector jars and our settings to `apache/spark:4.0.2` |
| `spark-defaults.conf` | Settings that every job gets |

### Jars

| Jar | Why it's there |
|---|---|
| `spark-sql-kafka-0-10` | Reads Kafka |
| `spark-token-provider-kafka-0-10`, `kafka-clients`, `commons-pool2` | Needed by the Kafka connector |
| `hadoop-aws` | S3A, which reads and writes the lake |
| `bundle` (AWS SDK v2) | Needed by S3A |

They are added when the image is built, so a job never downloads anything. Their versions have to
match Spark 4.0.2, Scala 2.13 and Hadoop 3.4.1.

### The lake

Jobs use the streaming job's key, `STREAMING_LAKE_ACCESS_KEY` and `STREAMING_LAKE_SECRET_KEY` from
`.env`. Compose passes them to the master's container as `AWS_ACCESS_KEY_ID` and
`AWS_SECRET_ACCESS_KEY`, the names the S3 library looks for.

Spark first writes to a temporary folder and then renames the files. On an object store a rename is a
copy and a delete, so this is slow for large data and needs the right to delete. That's why the check
writes to `staging/`, where the key may delete. The S3A committers avoid the renames, but they need the
`spark-hadoop-cloud` jar, which we don't have.

## Start it

```bash
docker compose up -d --build
docker compose ps spark-cluster-master spark-cluster-worker spark-cluster-history
```

The worker should be `ALIVE` on http://localhost:8090.

## Submit a job

Every job is started the same way, from the master's container:

```bash
docker compose exec spark-cluster-master /opt/spark/bin/spark-submit /opt/etl/<path to the job>
```

`etl/` is mounted at `/opt/etl`, so a changed job doesn't need a new image. For the check:

```bash
docker compose exec spark-cluster-master /opt/spark/bin/spark-submit /opt/etl/ingestion/lake_check.py
```

It ends with `OK: the same 10,000 rows were read back.`

## Logs

- **The job itself:** in the terminal where you submitted it.
- **Its jobs, stages and tasks:** http://localhost:18080, a few seconds after it finishes.
- **Master and worker:** `docker compose logs spark-cluster-master` or `spark-cluster-worker`.
- **Executors:** open http://localhost:8091 and choose `stdout` or `stderr` next to the executor.
  `KILLED` next to a finished executor is normal: Spark stops it when the job is done. These logs are
  lost when the worker's container is recreated.

If a job waits with `Initial job has not accepted any resources`, the worker is down or busy. Check
http://localhost:8090.