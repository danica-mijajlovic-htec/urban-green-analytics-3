import io

import check_lake
from publish import MESSAGE_KEY, READINGS
from pyspark.sql import functions as sf
from test_parsing import message, parse


def test_report_counts_each_problem(spark, capsys):
    sent = parse(spark, message(value=1.0), message(value=2.0), message(value=3.0))
    sent = sent.withColumn("offset", sf.monotonically_increasing_id())
    sent = sent.select(*MESSAGE_KEY).persist()
    first, second, third = [row["offset"] for row in sent.orderBy("offset").collect()]
    stored = sent.withColumn("wrong_day", sf.lit(False))
    altered = stored.where(sf.col("offset") == second)
    altered = altered.withColumn("payload", sf.lit(b"other"))
    twice = stored.where(sf.col("offset") == third)

    # The first is missing, the second altered, the third stored twice.
    check_lake.report(sent, altered.union(twice).union(twice))

    assert capsys.readouterr().out.splitlines() == [
        "checked on the topic: 3",
        "missing from the lake: 1",
        "in the lake more than once: 1",
        "changed in the lake: 1",
        "filed under the wrong day: 0",
    ]


def test_row_in_another_days_folder_is_flagged(spark, tmp_path, monkeypatch):
    rows = parse(spark, message()).select(*MESSAGE_KEY, "recorded_at")
    folder = tmp_path / "recorded_date=1999-01-01"
    rows.write.parquet(str(folder))
    files = [str(path) for path in folder.glob("*.parquet")]
    monkeypatch.setattr(check_lake, "lake_files", lambda s3, target: files)

    day = sf.to_date(sf.timestamp_seconds("recorded_at"))
    [row] = check_lake.read_lake(spark, None, READINGS, day).collect()

    assert row["wrong_day"]


class Checkpoint:
    def list_objects_v2(self, **request):
        names = ("", 10, 2, 9)
        return {"Contents": [{"Key": f"{request['Prefix']}{n}"} for n in names]}

    def get_object(self, **request):
        batch = request["Key"].rsplit("/", 1)[1]
        text = f'v1\n{{"conf":{{}}}}\n{{"sensor-readings":{{"0":{batch}}}}}'
        return {"Body": io.BytesIO(text.encode())}


def test_offsets_come_from_the_last_finished_batch():
    offsets = check_lake.processed_offsets(Checkpoint())

    assert offsets == '{"sensor-readings":{"0":10}}'
