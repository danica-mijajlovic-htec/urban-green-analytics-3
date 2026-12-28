import sys

from pyspark.sql import SparkSession
from pyspark.sql import functions as sf

PATH = "s3a://urban-green-control/staging/sensor_readings/smoke_test"

spark = SparkSession.builder.appName("smoke-test").getOrCreate()

df = spark.range(0, 100_000, numPartitions=4).withColumn(
    "sensor_id", sf.col("id") % 525
)
df.write.mode("overwrite").parquet(PATH)

back = spark.read.parquet(PATH)
read = back.count()
written = df.count()
if read != written or not df.exceptAll(back).isEmpty():
    spark.stop()
    sys.exit(f"Smoke test failed: wrote {written} rows, read back {read}")
print(f"Smoke test passed: {read} rows written and read back unchanged")

back.groupBy("sensor_id").count().show(5)  # shuffle

if "--wait" in sys.argv:
    input("UI is at http://localhost:4040, press Enter to exit ")

spark.stop()
