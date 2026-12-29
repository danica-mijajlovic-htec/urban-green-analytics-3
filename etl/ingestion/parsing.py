import uuid

from pyspark.sql import DataFrame
from pyspark.sql import functions as sf
from pyspark.sql.types import BooleanType

from etl.ingestion.schemas import READING_SCHEMA

EVENT_ID_NAMESPACE = uuid.UUID("5c1f7a0e-3b52-4d1c-9a57-6f0e2b8c4d19")

MIN_RECORDED_AT = -62_135_596_800
MAX_RECORDED_AT = 253_402_300_799


def is_valid_event_id(
    event_id: str | None,
    serial_number: str | None,
    recorded_at: int | None,
) -> bool:
    """Check the deterministic identifier defined by the simulator."""
    if event_id is None or serial_number is None or recorded_at is None:
        return False

    expected = uuid.uuid5(
        EVENT_ID_NAMESPACE,
        f"{serial_number}:{recorded_at}",
    )

    return event_id == str(expected)


def parse_readings(messages: DataFrame) -> DataFrame:
    """Parse Kafka messages while preserving their source metadata."""
    payload_text = sf.col("value").cast("string")

    return messages.select(
        sf.col("value").alias("payload"),
        sf.col("timestamp").alias("kafka_timestamp"),
        "topic",
        "partition",
        "offset",
        sf.from_json(
            payload_text,
            READING_SCHEMA,
            {
                "mode": "PERMISSIVE",
                "columnNameOfCorruptRecord": "_corrupt_record",
                "allowSingleQuotes": "false",
                "allowNonNumericNumbers": "false",
            },
        ).alias("reading"),
        sf.try_parse_json(payload_text).alias("_json"),
    )


def classify_readings(parsed: DataFrame) -> DataFrame:
    """Identify messages that cannot be accepted as raw readings."""
    valid_event_id = sf.udf(is_valid_event_id, BooleanType())

    recorded_at = sf.col("reading.recorded_at")
    serial_number = sf.col("reading.serial_number")

    serial_type = sf.schema_of_variant(
        sf.try_variant_get(
            sf.col("_json"),
            "$.serial_number",
            "variant",
        )
    )

    error_reason = (
        sf.when(
            sf.col("reading._corrupt_record").isNotNull() | sf.col("_json").isNull(),
            "malformed_json_or_invalid_type",
        )
        .when(
            serial_number.isNull() | (sf.length(sf.trim(serial_number)) == 0),
            "missing_serial_number",
        )
        .when(
            serial_type != "STRING",
            "invalid_serial_number_type",
        )
        .when(
            recorded_at.isNull(),
            "missing_or_invalid_recorded_at",
        )
        .when(
            ~recorded_at.between(MIN_RECORDED_AT, MAX_RECORDED_AT),
            "invalid_recorded_at",
        )
        .when(
            sf.col("reading.value").isNull(),
            "missing_or_invalid_value",
        )
        .when(
            ~valid_event_id(
                sf.col("reading.event_id"),
                serial_number,
                recorded_at,
            ),
            "invalid_event_id",
        )
    )

    return parsed.withColumn("error_reason", error_reason)


def shape_readings(classified: DataFrame) -> DataFrame:
    """Prepare structurally valid readings for raw storage."""
    return classified.filter(sf.col("error_reason").isNull()).select(
        "reading.event_id",
        "reading.serial_number",
        "reading.recorded_at",
        "reading.value",
        "payload",
        "kafka_timestamp",
        "topic",
        "partition",
        "offset",
        sf.to_date(sf.timestamp_seconds(sf.col("reading.recorded_at"))).alias(
            "recorded_date"
        ),
    )


def shape_quarantine(classified: DataFrame) -> DataFrame:
    """Preserve rejected messages and their rejection reasons."""
    return classified.filter(sf.col("error_reason").isNotNull()).select(
        "payload",
        "kafka_timestamp",
        "topic",
        "partition",
        "offset",
        "error_reason",
        sf.to_date("kafka_timestamp").alias("kafka_date"),
    )
