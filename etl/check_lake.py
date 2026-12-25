"""Checks that the cluster can write to the lake and read from it.

Makes one day of readings, writes them as Parquet, reads them back and
compares the two. Exits with 1 if they differ. Run it with:

    docker compose run --rm spark-job-submit etl/check_lake.py
"""

import sys

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as sf

# The key of the streaming job may also delete here, which a second run
# needs to replace the first.
PATH = "s3a://urban-green-control/staging/sensor_readings/check_lake"

SENSORS = 525
READINGS_PER_SENSOR = 144
START = 1_790_812_800  # 2026-10-01 00:00 UTC


def make_readings(spark: SparkSession) -> DataFrame:
    """One reading per sensor every 10 minutes, always the same ones."""
    rows = spark.range(0, SENSORS * READINGS_PER_SENSOR, numPartitions=4)
    interval = sf.floor(sf.col("id") / SENSORS)
    return rows.select(
        (sf.col("id") % SENSORS).alias("sensor"),
        (sf.lit(START) + interval * 600).alias("recorded_at"),
        (20 + sf.col("id") * 7 % 100 / 10).alias("value"),
    )


def main() -> int:
    spark = SparkSession.builder.appName("check-lake").getOrCreate()
    describe = spark.sparkContext.setJobDescription

    readings = make_readings(spark)

    describe("1. Write the readings to the lake")
    readings.write.mode("overwrite").parquet(PATH)

    stored = spark.read.parquet(PATH)

    describe("2. Count the readings of each sensor")
    per_sensor = stored.groupBy("sensor").count()
    complete = per_sensor.where(sf.col("count") == READINGS_PER_SENSOR).count()

    describe("3. Compare with what was written")
    lost = readings.exceptAll(stored).count()
    added = stored.exceptAll(readings).count()

    spark.stop()

    print(f"Sensors with {READINGS_PER_SENSOR} readings: {complete} of {SENSORS}")
    print(f"Rows lost: {lost}, rows added: {added}")
    if complete == SENSORS and lost == 0 and added == 0:
        print("The lake returned the same rows.")
        return 0
    print("The lake returned different rows.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
