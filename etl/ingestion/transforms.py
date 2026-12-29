"""Parsing and shaping of sensor readings, without any I/O."""

from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as sf
from pyspark.sql import types as st

READING_SCHEMA = st.StructType(
    [
        st.StructField("event_id", st.StringType()),
        st.StructField("serial_number", st.StringType()),
        st.StructField("recorded_at", st.LongType()),
        st.StructField("value", st.DoubleType()),
    ]
)
SOURCE_COLUMNS = ["payload", "kafka_timestamp", "topic", "partition", "offset"]
UUID_PATTERN = r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"
MIN_RECORDED_AT = 946_684_800  # 2000-01-01 UTC
MAX_RECORDED_AT = 4_102_444_800  # 2100-01-01 UTC


def parse(messages: DataFrame) -> DataFrame:
    text = sf.col("value").cast("string")
    return messages.select(
        sf.col("value").alias("payload"),
        sf.col("timestamp").alias("kafka_timestamp"),
        "topic",
        "partition",
        "offset",
        sf.from_json(text, READING_SCHEMA).alias("reading"),
        sf.try_parse_json(text).isNotNull().alias("is_json"),
    )


def error_reason() -> Column:
    """Why a message is unusable, or null if it is fine."""
    missing = sf.lit(False)
    for name in READING_SCHEMA.fieldNames():
        missing |= sf.col(f"reading.{name}").isNull()
    recorded_at = sf.col("reading.recorded_at")
    return (
        sf.when(~sf.col("is_json"), "invalid_json")
        .when(missing, "missing_or_wrong_type_field")
        .when(
            ~recorded_at.between(MIN_RECORDED_AT, MAX_RECORDED_AT),
            "invalid_recorded_at",
        )
        .when(~sf.col("reading.event_id").rlike(UUID_PATTERN), "invalid_event_id")
    )


def valid_readings(parsed: DataFrame) -> DataFrame:
    return (
        parsed.filter(error_reason().isNull())
        .select("reading.*", *SOURCE_COLUMNS)
        .withColumn("recorded_date", sf.to_date(sf.timestamp_seconds("recorded_at")))
    )


def quarantined_messages(parsed: DataFrame) -> DataFrame:
    return (
        parsed.withColumn("error_reason", error_reason())
        .filter(sf.col("error_reason").isNotNull())
        .select(*SOURCE_COLUMNS, "error_reason")
        .withColumn("kafka_date", sf.to_date("kafka_timestamp"))
    )
