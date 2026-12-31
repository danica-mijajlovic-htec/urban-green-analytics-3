from check_exactly_once import MESSAGE, compare, up_to


def messages(spark, *offsets):
    rows = [("sensor-readings", 0, offset, "time", "payload") for offset in offsets]
    return spark.createDataFrame(rows, MESSAGE)


def test_equal_topic_and_lake(spark):
    assert compare(messages(spark, 1, 2), messages(spark, 2, 1)) == (0, 0, 0)


def test_message_missing_from_lake(spark):
    assert compare(messages(spark, 1, 2), messages(spark, 1)) == (1, 0, 0)


def test_row_not_on_topic(spark):
    assert compare(messages(spark, 1), messages(spark, 1, 2)) == (0, 1, 0)


def test_offset_written_twice(spark):
    assert compare(messages(spark, 1), messages(spark, 1, 1)) == (0, 0, 1)


def test_rows_past_the_end_offset_are_left_out(spark):
    rows = up_to(messages(spark, 1, 2, 3), '{"sensor-readings":{"0":2}}')
    assert [row.offset for row in rows.collect()] == [1]
