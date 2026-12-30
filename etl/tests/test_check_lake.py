from check_lake import compare, read_offsets

COLUMNS = "partition INT, offset BIGINT, payload BINARY"


def messages(spark, *places, payload=b"reading"):
    rows = [(partition, offset, payload) for partition, offset in places]
    return spark.createDataFrame(rows, COLUMNS)


def test_offsets_are_read_from_the_plan_of_a_batch():
    plan = 'v1\n{"batchWatermarkMs":0}\n{"sensor-readings":{"1":20,"0":10}}'
    assert read_offsets(plan) == {0: 10, 1: 20}


def test_everything_is_stored_once(spark):
    sent = messages(spark, (0, 0), (0, 1), (1, 0))
    result = compare(sent, sent, {0: 2, 1: 1})

    assert result["on the topic"] == result["in the lake once"] == 3
    assert result["waiting"] == result["lost"] == result["more than once"] == 0


def test_missing_message_of_a_finished_batch_is_lost(spark):
    sent = messages(spark, (0, 0), (0, 1), (0, 2))
    result = compare(sent, messages(spark, (0, 1)), {0: 3})

    assert result["lost"] == 2
    assert result["waiting"] == 0


def test_batch_that_is_still_writing_is_waiting(spark):
    # Offsets 1 to 3 are one batch, and only 3 is in the lake so far.
    sent = messages(spark, (0, 0), (0, 1), (0, 2), (0, 3), (1, 0))
    result = compare(sent, messages(spark, (0, 0), (0, 3)), {0: 1})

    assert result["in the lake once"] == 1
    assert result["waiting"] == 4
    assert result["lost"] == 0


def test_message_stored_twice_is_found(spark):
    sent = messages(spark, (0, 0))
    assert compare(sent, sent.union(sent), {0: 1})["more than once"] == 1


def test_changed_message_is_found(spark):
    sent = messages(spark, (0, 0))
    stored = messages(spark, (0, 0), payload=b"other")
    assert compare(sent, stored, {0: 1})["changed"] == 1
