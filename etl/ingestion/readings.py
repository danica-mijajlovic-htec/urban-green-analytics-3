"""Turns Kafka messages into sensor readings.

Nothing here reads Kafka or writes to the lake, so every step can be
tried on a few messages made by hand.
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

# What the simulator sends, with the types from docs/data-lake.md.
READING_SCHEMA = StructType(
    [
        StructField("event_id", StringType()),
        StructField("serial_number", StringType()),
        StructField("recorded_at", LongType()),
        StructField("value", DoubleType()),
    ]
)

UUID_PATTERN = "^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$"

# The last second of the year 9999. A bigger number is not a time in
# seconds, most likely it is in milliseconds.
MAX_RECORDED_AT = 253_402_300_799

SOURCE_COLUMNS = ["payload", "kafka_timestamp", "topic", "partition", "offset"]


def parse_messages(messages: DataFrame) -> DataFrame:
    """Adds the fields of the reading and an error to every message.

    The error is null when the message is a valid reading. A strange
    value is not an error, the warehouse decides about those.
    """
    text = sf.col("value").cast("string")
    # NaN is not part of JSON, but Spark accepts it unless told not to.
    options = {"allowNonNumericNumbers": "false"}
    parsed = messages.select(
        sf.col("value").alias("payload"),
        sf.col("timestamp").alias("kafka_timestamp"),
        "topic",
        "partition",
        "offset",
        sf.get_json_object(text, "$").startswith("{").alias("is_object"),
        sf.from_json(text, READING_SCHEMA, options).alias("reading"),
    )
    return parsed.select("reading.*", *SOURCE_COLUMNS, find_error().alias("error"))


def find_error() -> Column:
    """The first reason why a message is not a valid reading."""
    error = sf.when(~sf.coalesce("is_object", sf.lit(False)), "not a JSON object")
    for field in READING_SCHEMA.names:
        error = error.when(
            sf.col(f"reading.{field}").isNull(),
            f"{field} is missing or has the wrong type",
        )
    recorded_at = sf.col("reading.recorded_at")
    return (
        error.when(
            ~sf.col("reading.event_id").rlike(UUID_PATTERN),
            "event_id is not a UUID",
        )
        .when(sf.trim("reading.serial_number") == "", "serial_number is empty")
        .when(
            ~recorded_at.between(1, MAX_RECORDED_AT),
            "recorded_at is not a time in seconds",
        )
    )


def valid_readings(parsed: DataFrame) -> DataFrame:
    """Readings for the lake, with the UTC day they were taken."""
    day = sf.to_date(sf.timestamp_seconds("recorded_at"))
    return (
        parsed.where(sf.col("error").isNull())
        .drop("error")
        .withColumn("recorded_date", day)
    )


def rejected_messages(parsed: DataFrame) -> DataFrame:
    """Messages for quarantine, with the UTC day Kafka got them."""
    return parsed.where(sf.col("error").isNotNull()).select(
        *SOURCE_COLUMNS,
        "error",
        sf.to_date("kafka_timestamp").alias("kafka_date"),
    )


def merge_readings(stored: DataFrame, incoming: DataFrame) -> DataFrame:
    """Joins the new readings with the ones already in the lake.

    Keeps one row for each event_id, and a stored one always wins. A
    row gets an error when its event_id already belongs to a different
    reading. If two different readings arrive together, neither is
    stored, because we can't know which one is right.
    """
    rows = stored.withColumn("stored", sf.lit(True)).unionByName(
        incoming.withColumn("stored", sf.lit(False))
    )
    same_event = Window.partitionBy("event_id")
    content = sf.struct("serial_number", "recorded_at", "value")
    stored_content = sf.max(sf.when(sf.col("stored"), content)).over(same_event)
    differs = sf.when(stored_content.isNotNull(), content != stored_content).otherwise(
        sf.min(content).over(same_event) != sf.max(content).over(same_event)
    )
    error = sf.when(differs, "event_id belongs to a different reading")

    first = Window.partitionBy("event_id", "error").orderBy(
        sf.desc("stored"), "kafka_timestamp", "partition", "offset"
    )
    return (
        rows.withColumn("error", error)
        .withColumn("copy", sf.row_number().over(first))
        .where((sf.col("copy") == 1) | sf.col("error").isNotNull())
        .drop("stored", "copy")
    )


def merge_rejected(stored: DataFrame, incoming: DataFrame) -> DataFrame:
    """Joins quarantined messages and keeps each message once."""
    return stored.unionByName(incoming).dropDuplicates(SOURCE_COLUMNS)
