import io
from datetime import datetime
from unittest.mock import Mock

import pytest
from verify_sensor_stream import (
    CHECKPOINT,
    CONTROL_BUCKET,
    TOPIC,
    committed_offsets,
    committed_range,
    compare,
    parquet_paths,
)

SCHEMA = (
    "topic string, partition int, offset long, "
    "kafka_timestamp timestamp, payload binary"
)

MESSAGES = [(0, "reading"), (1, "reading"), (2, "reading")]


def messages(spark, values, partition=0):
    return spark.createDataFrame(
        [
            (
                TOPIC,
                partition,
                offset,
                datetime(2026, 12, 30, 12),
                payload.encode(),
            )
            for offset, payload in values
        ],
        SCHEMA,
    )


@pytest.mark.parametrize(
    ("values", "missing", "unexpected", "duplicates"),
    [
        (MESSAGES, 0, 0, 0),
        ([(0, "reading"), (2, "reading")], 1, 0, 0),
        (MESSAGES + [(1, "reading")], 0, 1, 1),
        (MESSAGES + [(3, "reading")], 0, 1, 0),
        (
            [(0, "reading"), (1, "changed"), (2, "reading")],
            1,
            1,
            0,
        ),
    ],
    ids=[
        "exact-match",
        "missing-message",
        "duplicate-message",
        "unexpected-message",
        "changed-payload",
    ],
)
def test_compare(spark, values, missing, unexpected, duplicates):
    result = compare(
        messages(spark, MESSAGES),
        messages(spark, values),
    )

    assert result == {
        "kafka_count": len(MESSAGES),
        "lake_count": len(values),
        "missing": missing,
        "unexpected": unexpected,
        "duplicates": duplicates,
    }


def test_committed_range_excludes_unfinished_messages(spark):
    actual = messages(spark, MESSAGES).unionByName(
        messages(spark, MESSAGES, partition=1)
    )

    scoped = committed_range(
        actual,
        {TOPIC: {"0": 2, "1": 1}},
    )

    positions = {(row.partition, row.offset) for row in scoped.collect()}

    assert positions == {(0, 0), (0, 1), (1, 0)}


def test_unknown_partition_is_not_silently_discarded(spark):
    actual = messages(spark, [(0, "reading")], partition=2)

    scoped = committed_range(actual, {TOPIC: {"0": 1}})

    assert scoped.count() == 1


def test_committed_offsets_uses_latest_completed_batch():
    s3 = Mock()
    s3.get_paginator.return_value.paginate.return_value = [
        {
            "Contents": [
                {"Key": f"{CHECKPOINT}/commits/2"},
                {"Key": f"{CHECKPOINT}/commits/9"},
            ]
        },
        {
            "Contents": [
                {"Key": f"{CHECKPOINT}/commits/10"},
                {"Key": f"{CHECKPOINT}/commits/.10.crc"},
            ]
        },
    ]

    s3.get_object.return_value = {
        "Body": io.BytesIO(b'v1\n{}\n{"sensor-readings":{"0":100}}')
    }

    batch_id, offsets = committed_offsets(s3)

    assert batch_id == 10
    assert offsets == {TOPIC: {"0": 100}}

    s3.get_object.assert_called_once_with(
        Bucket=CONTROL_BUCKET,
        Key=f"{CHECKPOINT}/offsets/10",
    )


def test_committed_offsets_fails_without_completed_batch():
    s3 = Mock()
    s3.get_paginator.return_value.paginate.return_value = [{}]

    with pytest.raises(
        RuntimeError,
        match="No committed streaming batch found",
    ):
        committed_offsets(s3)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"v2\n{}\n{}",
        b'v1\n{}\n{"another-topic":{"0":100}}',
    ],
)
def test_invalid_checkpoint_offsets(content):
    s3 = Mock()
    s3.get_paginator.return_value.paginate.return_value = [
        {"Contents": [{"Key": f"{CHECKPOINT}/commits/1"}]}
    ]

    s3.get_object.return_value = {"Body": io.BytesIO(content)}

    with pytest.raises(RuntimeError):
        committed_offsets(s3)


def test_parquet_paths_reads_all_pages():
    s3 = Mock()
    s3.get_paginator.return_value.paginate.return_value = [
        {
            "Contents": [
                {"Key": "raw/day1/readings.parquet"},
                {"Key": "raw/day1/_SUCCESS"},
            ]
        },
        {"Contents": [{"Key": "raw/day2/readings.parquet"}]},
    ]

    assert parquet_paths(s3, "raw/") == [
        "s3a://urban-green-lake/raw/day1/readings.parquet",
        "s3a://urban-green-lake/raw/day2/readings.parquet",
    ]
