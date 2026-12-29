import time
from datetime import date
from uuid import uuid4

from pyspark.sql import SparkSession

from etl.ingestion.config import STAGING_PATH
from etl.ingestion.publication import (
    LakeObjects,
    publish_partitions,
    read_existing_partitions,
)

SCHEMA = "id LONG, value DOUBLE, recorded_date DATE"

DAY_ONE = date(2026, 12, 27)
DAY_TWO = date(2026, 12, 28)


def main() -> None:
    spark = (
        SparkSession.builder.appName("publication-smoke-test")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )

    objects = LakeObjects(spark)

    dataset_path = f"{STAGING_PATH}/publication_smoke/{uuid4().hex}"

    batch_id = time.time_ns()

    try:
        initial = spark.createDataFrame(
            [
                (1, 24.5, DAY_ONE),
                (2, 18.0, DAY_ONE),
                (3, 30.0, DAY_TWO),
            ],
            schema=SCHEMA,
        )

        publish_partitions(
            objects,
            initial,
            dataset_path,
            "recorded_date",
            "readings.parquet",
            batch_id,
        )

        keys = objects.list_keys(f"{dataset_path}/")

        assert len(keys) == 2
        assert all(key.endswith("/readings.parquet") for key in keys)

        existing = read_existing_partitions(
            spark,
            objects,
            initial,
            dataset_path,
            "recorded_date",
            [DAY_ONE, DAY_TWO],
            "readings.parquet",
        )

        assert existing.count() == 3

        print("Initial publication passed")

        day_one = read_existing_partitions(
            spark,
            objects,
            initial,
            dataset_path,
            "recorded_date",
            [DAY_ONE],
            "readings.parquet",
        )

        incoming = spark.createDataFrame(
            [(4, 26.5, DAY_ONE)],
            schema=SCHEMA,
        )

        replacement = day_one.unionByName(incoming)

        publish_partitions(
            objects,
            replacement,
            dataset_path,
            "recorded_date",
            "readings.parquet",
            batch_id + 1,
        )

        result = read_existing_partitions(
            spark,
            objects,
            initial,
            dataset_path,
            "recorded_date",
            [DAY_ONE, DAY_TWO],
            "readings.parquet",
        )

        rows = result.collect()

        assert len(rows) == 4
        assert {row.id for row in rows} == {1, 2, 3, 4}
        assert len(objects.list_keys(f"{dataset_path}/")) == 2

        for attempted_batch in (batch_id, batch_id + 1):
            temporary_prefix = f"{STAGING_PATH}/recorded_date/{attempted_batch}/"

            assert not objects.list_keys(temporary_prefix)

        print("Replacement publication passed")
        print("Temporary object cleanup passed")
        print("Publication smoke test passed")

    finally:
        try:
            objects.delete_prefix(f"{dataset_path}/")
        finally:
            objects.close()
            spark.stop()


if __name__ == "__main__":
    main()
