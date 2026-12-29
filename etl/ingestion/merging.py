from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as sf

from etl.ingestion.parsing import shape_quarantine


def merge_readings(
    existing: DataFrame,
    incoming: DataFrame,
) -> tuple[DataFrame, DataFrame]:
    """Merge readings and quarantine conflicting identifiers."""

    accepted = existing.select(
        "event_id",
        "serial_number",
        "recorded_at",
        "value",
    )

    matched = incoming.alias("incoming").join(
        accepted.alias("accepted"),
        on="event_id",
        how="left",
    )

    same_reading = (
        (sf.col("incoming.serial_number") == sf.col("accepted.serial_number"))
        & (sf.col("incoming.recorded_at") == sf.col("accepted.recorded_at"))
        & (sf.col("incoming.value") == sf.col("accepted.value"))
    )

    existing_conflicts = matched.filter(
        sf.col("accepted.event_id").isNotNull() & ~same_reading
    ).select("incoming.*")

    new_readings = matched.filter(sf.col("accepted.event_id").isNull()).select(
        "incoming.*"
    )

    variants = new_readings.groupBy("event_id").agg(
        sf.countDistinct(
            sf.struct(
                "serial_number",
                "recorded_at",
                "value",
            )
        ).alias("variant_count")
    )

    classified = new_readings.join(
        variants,
        on="event_id",
        how="inner",
    )

    new_conflicts = classified.filter(sf.col("variant_count") > 1).drop("variant_count")

    candidates = classified.filter(sf.col("variant_count") == 1).drop("variant_count")

    window = Window.partitionBy("event_id").orderBy(
        "kafka_timestamp",
        "topic",
        "partition",
        "offset",
        "payload",
    )

    unique_new = (
        candidates.withColumn(
            "_row_number",
            sf.row_number().over(window),
        )
        .filter(sf.col("_row_number") == 1)
        .drop("_row_number")
    )

    merged = existing.unionByName(unique_new)

    conflicts = existing_conflicts.unionByName(new_conflicts).withColumn(
        "error_reason",
        sf.lit("conflicting_event_id"),
    )

    return merged, shape_quarantine(conflicts)


def merge_quarantine(
    existing: DataFrame,
    incoming: DataFrame,
) -> DataFrame:
    """Merge quarantined messages without duplicating retries."""

    combined = existing.withColumn("_priority", sf.lit(0)).unionByName(
        incoming.withColumn("_priority", sf.lit(1))
    )

    window = Window.partitionBy(
        "topic",
        "partition",
        "offset",
        "kafka_timestamp",
        "payload",
    ).orderBy(
        "_priority",
        "error_reason",
    )

    return (
        combined.withColumn(
            "_row_number",
            sf.row_number().over(window),
        )
        .filter(sf.col("_row_number") == 1)
        .drop("_row_number", "_priority")
    )
