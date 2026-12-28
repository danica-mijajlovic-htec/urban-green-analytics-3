# Spark standalone cluster

Apache Spark is the processing engine of the Urban Green Analytics
Platform. It will process sensor readings from Kafka and run batch
transformations over data stored in MinIO.

## Cluster setup

The development cluster consists of two Docker Compose services:

- `spark-master`: manages cluster resources and allocates them to
  Spark applications.
- `spark-worker`: provides resources and launches executor processes.

Both services use the same custom image, `urban-green-spark:4.0.2`,
built from the official `apache/spark:4.0.2` image.

The worker provides two CPU cores and 4 GiB of executor memory.
These limits leave resources available for the other platform
services. They are Spark resource allocation limits, not strict
Docker container memory limits.

Start the cluster:

```bash
docker compose up -d --build --wait spark-master spark-worker
```

The master should show one alive worker with two cores and
4 GiB of available memory.

## Dependencies

The following JARs are downloaded from Maven Central at image build
time and placed in Spark's JAR directory.

| Dependency | Version | Purpose |
| --- | --- | --- |
| spark-sql-kafka-0-10_2.13 | 4.0.2 | Kafka integration |
| spark-token-provider-kafka-0-10_2.13 | 4.0.2 | Kafka token provider |
| kafka-clients | 3.9.0 | Communication with Kafka brokers |
| commons-pool2 | 2.12.1 | Resource pooling for the Kafka connector |
| hadoop-aws | 3.4.1 | Hadoop S3A connector |
| AWS SDK v2 bundle | 2.29.52 | Communication with S3-compatible storage |

The versions match Spark 4.0.2, Scala 2.13 and Hadoop 3.4.1.
Downloading dependencies during the image build avoids dependency
downloads when applications start.

The container uses Python 3.10. ETL code must remain compatible with
this version. PySpark 4.0.2 is available in the project's `etl`
dependency group, and Ruff checks ETL files against Python 3.10.

## Data lake access

Spark accesses MinIO through Hadoop's S3A connector using
`s3a://` paths.

The configuration is stored in `spark-defaults.conf` and mounted
read-only into both Spark containers.

The internal S3 endpoint is `http://minio-data-lake:9000`.
Path-style access is enabled because MinIO is accessed through
a Docker service hostname.

The streaming credentials are read from `.env`:

- `STREAMING_LAKE_ACCESS_KEY`
- `STREAMING_LAKE_SECRET_KEY`

Docker Compose maps them to `AWS_ACCESS_KEY_ID` and
`AWS_SECRET_ACCESS_KEY` only in the `spark-master` container,
where applications are submitted.

Spark reads the credentials from the driver's environment
and passes them through the application's Hadoop configuration
to the executors. S3A uses `SimpleAWSCredentialsProvider`
to obtain these credentials.

The worker does not need its own credential environment
variables.

No credentials are stored in the Spark configuration or the
Docker image. The MinIO root credentials are not used by Spark.

## Submitting applications

Applications are submitted from the `spark-master` container
using `spark-submit` in client deploy mode.

Spark Standalone does not support cluster deploy mode for Python
applications. In client mode, the driver runs in the submitting
container, while executors run on the worker.

The driver advertises `spark-master` as its hostname so that
executors can reach it through the Docker network.

The `etl/` directory is mounted read-only at `/opt/etl`.

## Parquet smoke test

Ensure that MinIO is running and its buckets, policies and users
have been initialized:

```bash
docker compose up -d --wait minio-data-lake

docker compose run --rm --no-deps minio-data-lake-setup
```

Submit the smoke test:

```bash
docker compose exec -T spark-master \
  /opt/spark/bin/spark-submit \
  --master spark://spark-master:7077 \
  --deploy-mode client \
  --conf spark.driver.host=spark-master \
  --conf spark.driver.bindAddress=0.0.0.0 \
  --executor-memory 1g \
  --total-executor-cores 2 \
  /opt/etl/spark_smoke_test.py
```

The smoke test creates four known sensor readings, repartitions
them into two partitions, writes them as Parquet and reads them
back through S3A.

The complete contents are compared with the original rows,
independently of row ordering.

A successful run prints:

```text
Verified rows: 4
Spark smoke test passed.
```

Each execution writes to a unique path under:

```text
s3a://urban-green-control/staging/sensor_readings/spark-smoke-test/
```

The control bucket's existing staging prefix is used to keep
synthetic test data separate from real sensor readings and
avoid granting additional permissions to the streaming user.

Each run leaves a small test dataset at the printed path.

## How Spark executes a job

A Spark application is coordinated by its driver. The driver
builds an execution plan and requests resources from the master.

The master allocates resources, and the worker launches an
executor for the application.

An executor performs the distributed computation. Data is
divided into partitions so that multiple tasks can process
different parts of the dataset in parallel.

The smoke test application uses one executor on `spark-worker`,
with two CPU cores and 1 GiB of executor heap memory.

### Lazy evaluation

Transformations describe how data should be processed without
immediately executing the complete computation.

In the smoke test, `repartition(2)` defines a redistribution
of the DataFrame. The Parquet write triggers its execution.

The subsequent `collect()` action retrieves the restored rows
to the driver for validation.

Only a small test dataset is collected. Collecting a large
dataset could exhaust driver memory.

### Jobs, stages and tasks

A job is a distributed computation submitted in response to
an action or an internal Spark operation.

A job is divided into stages according to its dependencies.
A task processes one partition within a stage.

An observed smoke test execution produced four completed jobs:

| Job | Executed stage | Tasks | Purpose |
| --- | --- | --- | --- |
| 0 | 0 | 2 | Shuffle before writing |
| 1 | 2 | 2 | Parquet output |
| 2 | 3 | 1 | Parquet schema discovery |
| 3 | 4 | 2 | Reading and collecting the restored rows |

One additional stage was skipped because the required shuffle
results were already available.

All seven tasks completed successfully on the worker's
executor, with no failed tasks. The driver did not execute
any distributed tasks.

The exact number of jobs and stages may vary depending on
Spark's execution plan and runtime optimizations.

### Shuffle

A shuffle redistributes data between partitions. It can
require serialization, disk I/O and network communication,
which makes it more expensive than operations that process
each partition independently.

In the smoke test, `repartition(2)` introduces a shuffle.

The Stages tab showed 252 bytes of shuffle output in stage 0
and 252 bytes of shuffle input in stage 2.

This demonstrates the dependency between the two stages.

### Object storage committers

Object stores do not provide filesystem-style atomic renames.
The default Parquet output committer uses rename operations,
which on S3 require copying and deleting objects.

The streaming user cannot delete objects from
`urban-green-lake`. Therefore, the default committer must not
be used for direct writes to the final lake prefixes.

However, the data lake design already defines a staged
publication procedure:

1. Spark writes the complete replacement dataset to a
   temporary prefix in `urban-green-control`, using one
   output partition.
2. The pipeline identifies the generated Parquet data object.
3. The pipeline publishes it to the stable destination key
   using S3 CopyObject, without deleting the existing object.
4. Temporary output is deleted from the control bucket
   after successful publication.

The streaming user already has read, write and delete
permissions within its assigned staging prefix.

S3A committers, such as the Magic and Staging committers,
use multipart uploads to avoid expensive output renames.
They can reduce the cost of committing large datasets,
but do not replace the publication and merge procedure
defined by the data lake design.

For the current workload and staged publication strategy,
the default committer is retained for temporary Spark output.
This accepts the additional copy and delete cost within
the staging area without requiring delete permissions in
the data bucket.

The pipeline must use the explicit publication procedure
rather than relying on filesystem-style renames or Spark's
overwrite mode against the final lake prefixes.

The smoke test verifies distributed Parquet writes and reads
within the staging area. The full publication procedure
will be implemented and tested with the streaming pipeline.

The cost of staging and publishing affected partitions
should be measured during pipeline implementation. S3A
committers can be reconsidered if this cost becomes
significant as data volumes grow.

See:

- [Data lake design](../../docs/data-lake.md)
- [MinIO permissions](../minio/README.md)
- [Hadoop S3A committers](https://hadoop.apache.org/docs/r3.4.1/hadoop-aws/tools/hadoop-aws/committers.html)

## Monitoring and logs

| Interface | URL | Purpose |
| --- | --- | --- |
| Master UI | http://localhost:8082 | Workers and applications |
| Worker UI | http://localhost:8083 | Executors and resources |
| Application UI | http://localhost:4040 | Jobs, stages and tasks |

All published UI ports are bound to localhost. The master's
internal RPC port 7077 is used through the Docker network.

To inspect a smoke test in the Application UI, run the same
submission command without `-T` and append `--inspect-ui`
after the Python script path.

The application waits for Enter after validating the dataset,
keeping the driver and its Web UI available for inspection.

The Application UI stops when the driver stops.

Master and worker service logs:

```bash
docker compose logs spark-master spark-worker
```

Driver logs are printed by `spark-submit`.

Executor stdout and stderr logs are written to application
directories under `/opt/spark/work-dir` in the worker container.
They are also accessible through the worker Web UI.

Both the master and the worker use `SPARK_PUBLIC_DNS=localhost`
to generate browser-accessible Web UI and executor log links.
Their internal Web UI ports match the published ports so that
the generated links remain valid outside the Docker network.