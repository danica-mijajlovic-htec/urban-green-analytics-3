import sys

from pyspark.sql import SparkSession
from pyspark.sql.functions import col

OUTPUT = "s3a://urban-green-control/staging/sensor_readings/lake_check"


def main() -> None:
    spark = SparkSession.builder.appName("lake-check").getOrCreate()
    written = spark.range(1000, numPartitions=4).withColumn("sensor", col("id") % 5)

    written.write.mode("overwrite").parquet(OUTPUT)
    read = spark.read.parquet(OUTPUT)
    matches = read.count() == written.count() and written.exceptAll(read).isEmpty()
    read.groupBy("sensor").count().show()
    spark.stop()

    if not matches:
        sys.exit("Rows read back differ from rows written")
    print("Same rows read back")


if __name__ == "__main__":
    main()
