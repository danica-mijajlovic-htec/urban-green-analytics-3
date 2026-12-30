import datetime as dt
import io

import pytest
from check_lake import (
    compare,
    late,
    processed_offsets,
    sent_twice,
    up_to,
    wrong_day,
)

MESSAGE = "partition int, offset long, fingerprint long"
READING = (
    "event_id string, serial_number string, recorded_at long, partition int, "
    "offset long, kafka_timestamp timestamp, folder_date string"
)
NOON = 1577966400  # 2020-01-02 12:00 UTC
GOOD = {
    "missing from the lake": 0,
    "in the lake twice": 0,
    "changed": 0,
    "not on the topic": 0,
}


def reading(event, recorded_at, offset, delay=0, day="2020-01-02"):
    sent = dt.datetime.fromtimestamp(recorded_at + delay, dt.timezone.utc)
    return (event, "UG-1", recorded_at, 0, offset, sent, day)


@pytest.mark.parametrize(
    ("stored", "problem"),
    [
        ([(0, 0, 7), (0, 1, 8), (1, 0, 9)], {}),
        ([(0, 0, 7), (1, 0, 9)], {"missing from the lake": 1}),
        ([(0, 0, 7), (0, 1, 8), (0, 1, 8), (1, 0, 9)], {"in the lake twice": 1}),
        ([(0, 0, 7), (0, 1, 5), (1, 0, 9)], {"changed": 1}),
        ([(0, 0, 7), (0, 1, 8), (1, 0, 9), (1, 1, 3)], {"not on the topic": 1}),
    ],
)
def test_compare_finds_each_problem(spark, stored, problem):
    topic = spark.createDataFrame([(0, 0, 7), (0, 1, 8), (1, 0, 9)], MESSAGE)
    lake = spark.createDataFrame(stored, MESSAGE)
    assert compare(topic, lake) == GOOD | problem


def test_everything_is_missing_from_an_empty_lake(spark):
    topic = spark.createDataFrame([(0, 0, 7), (0, 1, 8)], MESSAGE)
    lake = spark.createDataFrame([], MESSAGE)
    assert compare(topic, lake) == GOOD | {"missing from the lake": 2}


def test_reading_in_another_day_is_found(spark):
    rows = [reading("a", NOON, 0), reading("b", NOON, 1, day="2020-01-03")]
    found = wrong_day(spark.createDataFrame(rows, READING)).collect()
    assert [row["event_id"] for row in found] == ["b"]


def test_reading_sent_again_is_counted_but_not_late(spark):
    rows = [
        reading("a", NOON, 0),
        reading("b", NOON + 600, 1),
        reading("a", NOON, 2, delay=86400),
    ]
    readings = spark.createDataFrame(rows, READING)
    assert sent_twice(readings) == {"readings sent again": 1}
    assert late(readings) == {"late readings": 0, "longest delay in minutes": 0}


def test_reading_behind_a_newer_one_is_late(spark):
    rows = [
        reading("a", NOON, 0),
        reading("c", NOON + 1200, 1),
        reading("b", NOON + 600, 2, delay=6600),
    ]
    found = late(spark.createDataFrame(rows, READING))
    assert found == {"late readings": 1, "longest delay in minutes": 110}


def test_unfinished_batch_is_left_out(spark):
    rows = [(0, 0, 1), (0, 1, 1), (1, 0, 1), (1, 5, 1)]
    kept = up_to(spark.createDataFrame(rows, MESSAGE), {"0": 1, "1": 5})
    assert sorted((r["partition"], r["offset"]) for r in kept.collect()) == [
        (0, 0),
        (1, 0),
    ]


class CheckpointS3:
    """A checkpoint where batch 10 is planned but not finished."""

    def get_paginator(self, _name):
        return self

    def paginate(self, **request):
        keys = [f"{request['Prefix']}{name}" for name in ("8", "9", ".9.crc", "10.tmp")]
        return [{"Contents": [{"Key": key} for key in keys]}]

    def get_object(self, **request):
        assert request["Key"].endswith("/offsets/9")
        body = b'v1\n{"batchWatermarkMs":0}\n{"sensor-readings":{"0":12,"1":7}}'
        return {"Body": io.BytesIO(body)}


def test_offsets_come_from_the_last_finished_batch():
    assert processed_offsets(CheckpointS3()) == (9, {"0": 12, "1": 7})
