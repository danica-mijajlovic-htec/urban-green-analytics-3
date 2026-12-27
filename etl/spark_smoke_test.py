import argparse
from uuid import uuid4

from pyspark.sql import SparkSession


def main() -> None:
    """Verify distributed Parquet writes and reads through S3A."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--inspect-ui", action="store_true")
    args = parser.parse_args()

    spark = SparkSession.builder.appName("Urban Green Spark Smoke Test").getOrCreate()

    output_path = (
        "s3a://urban-green-control/staging/sensor_readings/"
        f"spark-smoke-test/{uuid4().hex}"
    )

    expected = [(1, 21.5), (2, 24.0), (3, 19.5), (4, 22.0)]

    try:
        readings = spark.createDataFrame(
            expected,
            schema="sensor_id long, value double",
        ).repartition(2)

        readings.write.mode("errorifexists").parquet(output_path)

        restored = spark.read.parquet(output_path)

        actual = sorted(tuple(row) for row in restored.collect())

        if actual != sorted(expected):
            raise RuntimeError("Parquet round-trip validation failed")

        print(f"Parquet dataset: {output_path}")
        print(f"Verified rows: {len(actual)}")
        print("Spark smoke test passed.")

        if args.inspect_ui:
            input("Press Enter to stop Spark after inspecting the Web UI.")

    finally:
        spark.stop()


if __name__ == "__main__":
    main()
