from pyspark.sql.types import (
    DoubleType,
    LongType,
    StringType,
    StructField,
    StructType,
)

READING_SCHEMA = StructType(
    [
        StructField("event_id", StringType()),
        StructField("serial_number", StringType()),
        StructField("recorded_at", LongType()),
        StructField("value", DoubleType()),
        StructField("_corrupt_record", StringType()),
    ]
)
