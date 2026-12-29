from datetime import date
from urllib.parse import urlsplit
from uuid import uuid4

from pyspark.sql import DataFrame, SparkSession

from etl.ingestion.config import STAGING_PATH


def split_s3_path(path: str) -> tuple[str, str]:
    """Extract the bucket and object key from an S3A path."""
    parsed = urlsplit(path)

    if parsed.scheme != "s3a" or not parsed.netloc:
        raise ValueError(f"Invalid S3A path: {path}")

    return parsed.netloc, parsed.path.lstrip("/")


class LakeObjects:
    """Perform S3 object operations through the existing Java SDK."""

    def __init__(self, spark: SparkSession):
        self.jvm = spark.sparkContext._jvm

        hadoop_conf = spark.sparkContext._jsc.hadoopConfiguration()

        aws = self.jvm.software.amazon.awssdk

        self.model = aws.services.s3.model

        self.client = (
            aws.services.s3.S3Client.builder()
            .endpointOverride(
                self.jvm.java.net.URI.create(hadoop_conf.get("fs.s3a.endpoint"))
            )
            .region(
                aws.regions.Region.of(
                    hadoop_conf.get("fs.s3a.endpoint.region", "us-east-1")
                )
            )
            .forcePathStyle(True)
            .credentialsProvider(
                aws.auth.credentials.EnvironmentVariableCredentialsProvider.create()
            )
            .build()
        )

    def list_keys(self, path: str) -> list[str]:
        """List all object keys under the given prefix."""
        bucket, prefix = split_s3_path(path)

        keys = []
        token = None

        while True:
            builder = (
                self.model.ListObjectsV2Request.builder().bucket(bucket).prefix(prefix)
            )

            if token is not None:
                builder.continuationToken(token)

            response = self.client.listObjectsV2(builder.build())

            objects = response.contents()

            for index in range(objects.size()):
                keys.append(objects.get(index).key())

            token = response.nextContinuationToken()

            if token is None:
                return keys

    def exists(self, path: str) -> bool:
        """Check whether an exact object key exists."""
        _, key = split_s3_path(path)

        return key in self.list_keys(path)

    def copy(self, source: str, destination: str) -> None:
        """Copy an object without deleting the destination first."""
        source_bucket, source_key = split_s3_path(source)
        destination_bucket, destination_key = split_s3_path(destination)

        request = (
            self.model.CopyObjectRequest.builder()
            .sourceBucket(source_bucket)
            .sourceKey(source_key)
            .destinationBucket(destination_bucket)
            .destinationKey(destination_key)
            .build()
        )

        self.client.copyObject(request)

    def delete_prefix(self, path: str) -> None:
        """Remove temporary objects under a staging prefix."""
        bucket, _ = split_s3_path(path)

        for key in self.list_keys(path):
            request = (
                self.model.DeleteObjectRequest.builder().bucket(bucket).key(key).build()
            )

            self.client.deleteObject(request)

    def close(self) -> None:
        """Release the S3 client resources."""
        self.client.close()


def read_existing_partitions(
    spark: SparkSession,
    objects: LakeObjects,
    template: DataFrame,
    dataset_path: str,
    partition_column: str,
    dates: list[date],
    filename: str,
) -> DataFrame:
    """Read existing objects for the affected dates only."""
    paths = []

    for partition_date in dates:
        path = (
            f"{dataset_path}/{partition_column}={partition_date.isoformat()}/{filename}"
        )

        if objects.exists(path):
            paths.append(path)

    if not paths:
        return template.limit(0)

    return (
        spark.read.option("basePath", dataset_path)
        .parquet(*paths)
        .select(*template.columns)
    )


def publish_partitions(
    objects: LakeObjects,
    data: DataFrame,
    dataset_path: str,
    partition_column: str,
    filename: str,
    batch_id: int,
) -> None:
    """Publish one canonical Parquet object per affected date."""

    if data.isEmpty():
        return

    expected_partitions = {
        f"{partition_column}={row[partition_column].isoformat()}"
        for row in data.select(partition_column).distinct().collect()
    }

    attempt_id = uuid4().hex

    staging_path = f"{STAGING_PATH}/{partition_column}/{batch_id}/{attempt_id}"

    (
        data.repartition(partition_column)
        .write.mode("errorifexists")
        .option("compression", "snappy")
        .option("maxRecordsPerFile", 0)
        .partitionBy(partition_column)
        .parquet(staging_path)
    )

    staging_bucket, staging_key = split_s3_path(staging_path)
    staging_prefix = f"{staging_key}/"

    files: dict[str, list[str]] = {}

    for key in objects.list_keys(f"{staging_path}/"):
        if not key.endswith(".parquet"):
            continue

        relative_key = key.removeprefix(staging_prefix)
        partition_name = relative_key.split("/", 1)[0]

        files.setdefault(partition_name, []).append(key)

    if set(files) != expected_partitions:
        raise RuntimeError("Unexpected staged partitions")

    for partition_name, keys in files.items():
        if len(keys) != 1:
            raise RuntimeError(
                f"Expected one Parquet file for {partition_name}, found {len(keys)}"
            )

    for partition_name, keys in files.items():
        source = f"s3a://{staging_bucket}/{keys[0]}"
        destination = f"{dataset_path}/{partition_name}/{filename}"

        objects.copy(source, destination)

    objects.delete_prefix(f"{staging_path}/")
