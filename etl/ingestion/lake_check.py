"""Check that Spark can write to the lake and read the same rows back.

How to run it is described in services/spark/README.md.
"""

import sys

from pyspark.sql import SparkSession
from pyspark.sql import functions as sf

DEFAULT_PATH = "s3a://urban-green-control/staging/sensor_readings/lake_check"


def main(path: str) -> None:
    spark = SparkSession.builder.appName("lake-check").getOrCreate()

    # 10,000 made-up readings from 5 sensors, in 4 partitions.
    readings = spark.range(0, 10_000, numPartitions=4).select(
        sf.col("id").alias("reading_id"),
        (sf.col("id") % 5).alias("sensor_id"),
        (sf.col("id") % 100 / 10).alias("value"),
    )
    readings.write.mode("overwrite").parquet(path)

    saved = spark.read.parquet(path)
    # Grouping needs all rows of a sensor in one place,
    # so it causes a shuffle.
    saved.groupBy("sensor_id").agg(
        sf.count("*").alias("readings"), sf.avg("value").alias("average")
    ).orderBy("sensor_id").show()

    missing = readings.exceptAll(saved).count()
    extra = saved.exceptAll(readings).count()
    spark.stop()
    if missing or extra:
        sys.exit(f"FAILED: {missing} rows are missing, {extra} are extra.")
    print("OK: the same 10,000 rows were read back.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PATH)
