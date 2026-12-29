"""Merging new readings with published ones, without any I/O."""

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as sf
from transforms import SOURCE_COLUMNS

CONTENT = ["serial_number", "recorded_at", "value"]
MESSAGE_ID = ["topic", "partition", "offset", "kafka_timestamp", "payload"]


def merge_readings(
    existing: DataFrame, incoming: DataFrame
) -> tuple[DataFrame, DataFrame]:
    """Return the readings to publish and the conflicting messages."""
    by_id = Window.partitionBy("event_id")
    version = sf.struct(*CONTENT)
    marked = (
        existing.withColumn("published", sf.lit(True))
        .unionByName(incoming.withColumn("published", sf.lit(False)))
        .withColumn("kept", sf.max(sf.when(sf.col("published"), version)).over(by_id))
        .withColumn("low", sf.min(version).over(by_id))
        .withColumn("high", sf.max(version).over(by_id))
        .withColumn(
            "ok",
            sf.when(sf.col("kept").isNotNull(), version == sf.col("kept")).otherwise(
                sf.col("low") == sf.col("high")
            ),
        )
    )
    first = by_id.orderBy(
        sf.col("published").desc(), "kafka_timestamp", "partition", "offset"
    )
    accepted = (
        marked.filter("ok")
        .withColumn("n", sf.row_number().over(first))
        .filter("n = 1")
        .select(*existing.columns)
    )
    conflicts = marked.filter("NOT ok").select(
        *SOURCE_COLUMNS, sf.lit("conflicting_event_id").alias("error_reason")
    )
    return accepted, conflicts


def merge_quarantine(existing: DataFrame, incoming: DataFrame) -> DataFrame:
    return existing.unionByName(incoming).dropDuplicates(MESSAGE_ID)
