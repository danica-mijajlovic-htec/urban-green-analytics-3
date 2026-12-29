from pyspark.sql import DataFrame, SparkSession
from readings import parse_messages, rejected_messages, valid_readings


def handle_batch(messages: DataFrame, batch_id: int) -> None:
    parsed = parse_messages(messages).cache()
    good = valid_readings(parsed)
    bad = rejected_messages(parsed)
    print(f"Batch {batch_id}: {good.count()} readings, {bad.count()} rejected.")
    good.show()
    parsed.unpersist()


def main() -> None:
    spark = (
        SparkSession.builder.appName("sensor-readings")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    messages = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", "kafka-broker:9092")
        .option("subscribe", "sensor-readings")
        .option("startingOffsets", "earliest")
        .option("maxOffsetsPerTrigger", 200_000)
        .load()
    )

    query = (
        messages.writeStream.foreachBatch(handle_batch)
        .trigger(availableNow=True)
        .start()
    )
    query.awaitTermination()


if __name__ == "__main__":
    main()
