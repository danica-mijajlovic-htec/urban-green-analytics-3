"""Turns Kafka messages into sensor readings.

Nothing here reads Kafka or writes the lake, so it can be tested alone.
"""

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as sf
from pyspark.sql.types import (
    DoubleType,
    LongType,
    StringType,
    StructField,
    StructType,
)

FIELDS = ["event_id", "serial_number", "recorded_at", "value"]
SOURCE = ["payload", "kafka_timestamp", "topic", "partition", "offset"]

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


def recorded_date() -> Column:
    """The UTC day on which a reading was taken."""
    return sf.to_date(sf.timestamp_seconds("recorded_at"))


def kafka_date() -> Column:
    """The UTC day on which a message reached Kafka."""
    return sf.to_date("kafka_timestamp")


def valid_readings(parsed: DataFrame) -> DataFrame:
    """Keep only the good messages."""
    return parsed.where(sf.col("error").isNull()).drop("error")


def rejected_messages(parsed: DataFrame) -> DataFrame:
    """Keep the bad messages as they came, and what is wrong."""
    return parsed.where(sf.col("error").isNotNull()).select(*SOURCE, "error")


def merge_readings(
    existing: DataFrame, incoming: DataFrame
) -> tuple[DataFrame, DataFrame]:
    """Join new readings with those in the lake, each event_id once.

    Returns the readings to store and the conflicts: messages that reuse
    an event_id for a different reading. A reading already in the lake
    always stays.
    """

    everything = existing.withColumn("stored", sf.lit(True)).unionByName(
        incoming.withColumn("stored", sf.lit(False))
    )

    event = Window.partitionBy("event_id")
    oldest_first = event.orderBy(
        sf.desc("stored"), "kafka_timestamp", "partition", "offset"
    )
    reading = sf.struct("serial_number", "recorded_at", "value")
    marked = (
        everything.withColumn("position", sf.row_number().over(oldest_first))
        .withColumn("same", reading == sf.first(reading).over(oldest_first))
        .withColumn("all_same", sf.min("same").over(event))
        .withColumn("any_stored", sf.max("stored").over(event))
    )
    keep = (sf.col("position") == 1) & (sf.col("any_stored") | sf.col("all_same"))
    conflict = ~sf.col("stored") & sf.when(
        sf.col("any_stored"), ~sf.col("same")
    ).otherwise(~sf.col("all_same"))

    conflicts = marked.where(conflict).withColumn(
        "error", sf.lit("conflicting event_id")
    )
    return marked.where(keep).select(*incoming.columns), rejected_messages(conflicts)


def merge_rejected(existing: DataFrame, incoming: DataFrame) -> DataFrame:
    """Join new bad messages with those in the lake, each one once."""
    return existing.unionByName(incoming).dropDuplicates(SOURCE)
