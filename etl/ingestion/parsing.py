from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as sf

READING_SCHEMA = (
    "event_id STRING, serial_number STRING, recorded_at BIGINT, value DOUBLE"
)
FIELDS = ["event_id", "serial_number", "recorded_at", "value"]
SOURCE_COLUMNS = ["topic", "partition", "offset", "kafka_timestamp"]

UUID_PATTERN = "^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$"
# 9999-12-31; larger values are usually milliseconds sent as seconds.
MAX_EPOCH_SECONDS = 253402300799


def from_kafka(records: DataFrame) -> DataFrame:
    """Keep the message and its origin, under the lake's names."""
    return records.select(
        sf.col("value").alias("payload"),
        "topic",
        "partition",
        "offset",
        sf.col("timestamp").alias("kafka_timestamp"),
    )


def parse_messages(messages: DataFrame) -> DataFrame:
    """Add the parsed fields and an error_reason, null for good rows."""
    text = sf.col("payload").cast("string")
    parsed = messages.withColumn("json", sf.try_parse_json(text)).withColumn(
        "reading", sf.from_json(text, READING_SCHEMA)
    )
    return parsed.select(
        "payload",
        *SOURCE_COLUMNS,
        "reading.*",
        _error_reason(text).alias("error_reason"),
    )


def to_readings(parsed: DataFrame) -> DataFrame:
    recorded_date = sf.to_date(sf.timestamp_seconds("recorded_at"))
    return parsed.where(sf.col("error_reason").isNull()).select(
        *FIELDS,
        "payload",
        *SOURCE_COLUMNS,
        recorded_date.alias("recorded_date"),
    )


def to_quarantine(parsed: DataFrame) -> DataFrame:
    return parsed.where(sf.col("error_reason").isNotNull()).select(
        "payload",
        *SOURCE_COLUMNS,
        "error_reason",
        sf.to_date("kafka_timestamp").alias("kafka_date"),
    )


def _is_one_object(text: Column) -> Column:
    # Spark's parsers stop after one value and ignore what follows.
    # Read it as a list with a 0 added: only one clean object gives 2.
    listed = sf.try_parse_json(sf.concat(sf.lit("["), text, sf.lit(",0]")))
    size = sf.json_array_length(sf.to_json(listed))
    is_braced = sf.trim(text).rlike(r"(?s)^\s*\{.*\}\s*$")
    return is_braced & (size == 2)


def _is_string(field: str) -> Column:
    # from_json turns numbers and objects into text, so check the type.
    value = sf.try_variant_get(sf.col("json"), f"$.{field}", "variant")
    return sf.schema_of_variant(value) == "STRING"


def _error_reason(text: Column) -> Column:
    recorded_at = sf.col("reading.recorded_at")
    valid = {
        "event_id": _is_string("event_id")
        & sf.col("reading.event_id").rlike(UUID_PATTERN),
        "serial_number": _is_string("serial_number")
        & (sf.trim(sf.col("reading.serial_number")) != ""),
        "recorded_at": (recorded_at > 0) & (recorded_at <= MAX_EPOCH_SECONDS),
        "value": sf.col("reading.value").isNotNull(),
    }
    is_object = sf.coalesce(_is_one_object(text), sf.lit(False))
    reason = sf.when(~is_object, "invalid_json")
    for field, is_valid in valid.items():
        is_valid = sf.coalesce(is_valid, sf.lit(False))
        reason = reason.when(~is_valid, f"invalid_{field}")
    return reason
