"""Turns Kafka messages into sensor readings.

Nothing here reads Kafka or writes the lake, so it can be tested alone.
"""

from pyspark.sql import DataFrame
from pyspark.sql import functions as sf
from pyspark.sql.types import (
    DoubleType,
    LongType,
    StringType,
    StructField,
    StructType,
)

FIELDS = ["event_id", "serial_number", "recorded_at", "value"]

MESSAGE_SCHEMA = StructType(
    [
        StructField("event_id", StringType()),
        StructField("serial_number", StringType()),
        StructField("recorded_at", LongType()),
        StructField("value", DoubleType()),
        # Spark puts the whole text here when it can't read it.
        StructField("_corrupt_record", StringType()),
    ]
)

UUID = "^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"
LAST_SECOND = 253402300799  # The end of the year 9999.


def parse_messages(messages: DataFrame) -> DataFrame:
    """Add a column for every field, and `error` if one is wrong."""
    parsed = messages.select(
        sf.from_json(sf.col("value").cast("string"), MESSAGE_SCHEMA).alias("m"),
        sf.col("value").alias("payload"),
        sf.col("timestamp").alias("kafka_timestamp"),
        "topic",
        "partition",
        "offset",
    ).select("m.*", "payload", "kafka_timestamp", "topic", "partition", "offset")

    missing = sf.concat_ws(
        ", ", *[sf.when(sf.col(name).isNull(), name) for name in FIELDS]
    )

    error = (
        sf.when(sf.col("_corrupt_record").isNotNull(), "invalid JSON or type")
        .when(missing != "", sf.concat(sf.lit("missing: "), missing))
        .when(~sf.col("event_id").rlike(UUID), "invalid event_id")
        .when(~sf.col("recorded_at").between(0, LAST_SECOND), "invalid recorded_at")
    )

    return parsed.withColumn("error", error).drop("_corrupt_record")


def valid_readings(parsed: DataFrame) -> DataFrame:
    """Keep the good message and add the day the reading was taken."""

    day = sf.to_date(sf.timestamp_seconds("recorded_at"))
    return (
        parsed.where(sf.col("error").isNull())
        .drop("error")
        .withColumn("recorded_date", day)
    )


def rejected_messages(parsed: DataFrame) -> DataFrame:
    """Keep the bad message, the reason and the day they arrived."""
    return parsed.where(sf.col("error").isNotNull()).select(
        "payload",
        "kafka_timestamp",
        "topic",
        "partition",
        "offset",
        "error",
        sf.to_date("kafka_timestamp").alias("kafka_date"),
    )
