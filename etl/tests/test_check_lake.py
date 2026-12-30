from check_lake import compare

COLUMNS = "partition INT, offset BIGINT, payload BINARY"


def messages(spark, *places, payload=b"reading"):
    rows = [(partition, offset, payload) for partition, offset in places]
    return spark.createDataFrame(rows, COLUMNS)


def test_everything_is_stored_once(spark):
    sent = messages(spark, (0, 0), (0, 1), (1, 0))
    result = compare(sent, sent)

    assert result["on the topic"] == result["in the lake once"] == 3
    assert result["lost"] == result["more than once"] == result["changed"] == 0


def test_newer_message_is_waiting_and_older_one_is_lost(spark):
    sent = messages(spark, (0, 0), (0, 1), (0, 2), (1, 0))
    result = compare(sent, messages(spark, (0, 1)))

    assert result["lost"] == 1
    assert result["waiting"] == 2


def test_message_stored_twice_is_found(spark):
    sent = messages(spark, (0, 0))
    assert compare(sent, sent.union(sent))["more than once"] == 1


def test_changed_message_is_found(spark):
    sent = messages(spark, (0, 0))
    stored = messages(spark, (0, 0), payload=b"other")
    assert compare(sent, stored)["changed"] == 1
