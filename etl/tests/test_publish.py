import shutil
from pathlib import Path

import pytest
from publish import clear_staging, process_batch
from pyspark.sql import functions as sf
from test_parsing import message, parse

OTHER_ID = "0b8e1c7a-1111-5222-8333-444455556666"
DAY = "urban-green-lake/raw/kafka/sensor_readings/recorded_date=2020-01-02"
QUARANTINE = "urban-green-lake/quarantine/kafka/sensor_readings"


class FolderS3:
    """The S3 calls publishing needs, with folders as buckets."""

    def __init__(self, root: Path):
        self.root = root

    def list_objects_v2(self, **request):
        bucket = self.root / request["Bucket"]
        files = [p for p in bucket.rglob("*") if p.is_file()]
        keys = [p.relative_to(bucket).as_posix() for p in files]
        return {
            "Contents": [{"Key": k} for k in keys if k.startswith(request["Prefix"])]
        }

    def copy_object(self, **request):
        source = request["CopySource"]
        target = self.root / request["Bucket"] / request["Key"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.root / source["Bucket"] / source["Key"], target)

    def delete_object(self, **request):
        (self.root / request["Bucket"] / request["Key"]).unlink()


class BrokenCopyS3(FolderS3):
    def copy_object(self, **request):
        raise ConnectionError("MinIO is unreachable")


def run(spark, root, *texts, first_offset=0, s3=None):
    parsed = parse(spark, *texts)
    parsed = parsed.withColumn("offset", sf.col("offset") + first_offset)
    process_batch(parsed, s3 or FolderS3(root), f"{root}/")


def published(spark, root):
    rows = spark.read.parquet(f"{root}/{DAY}/readings.parquet").collect()
    return sorted(row["value"] for row in rows)


def quarantined(spark, root):
    return spark.read.parquet(str(root / QUARANTINE)).collect()


def test_later_batch_is_merged_into_the_same_file(spark, tmp_path):
    run(spark, tmp_path, message())

    late = message(event_id=OTHER_ID, value=1.0)
    run(spark, tmp_path, late, first_offset=1)

    assert published(spark, tmp_path) == [1.0, 58.09]
    assert [p.name for p in (tmp_path / DAY).iterdir()] == ["readings.parquet"]
    assert not list((tmp_path / "urban-green-control").rglob("*.parquet"))


def test_reading_sent_twice_is_kept_twice(spark, tmp_path):
    run(spark, tmp_path, message())

    run(spark, tmp_path, message(), first_offset=1)

    assert published(spark, tmp_path) == [58.09, 58.09]


def test_running_a_batch_again_adds_nothing(spark, tmp_path):
    run(spark, tmp_path, message(), "hello")

    run(spark, tmp_path, message(), "hello")

    assert published(spark, tmp_path) == [58.09]
    assert len(quarantined(spark, tmp_path)) == 1


def test_quarantine_keeps_messages_from_earlier_batches(spark, tmp_path):
    run(spark, tmp_path, "hello")

    run(spark, tmp_path, "oops", first_offset=1)

    payloads = sorted(bytes(row["payload"]) for row in quarantined(spark, tmp_path))
    assert payloads == [b"hello", b"oops"]


def test_failed_copy_keeps_the_published_file(spark, tmp_path):
    run(spark, tmp_path, message())
    broken = BrokenCopyS3(tmp_path)

    with pytest.raises(ConnectionError):
        run(spark, tmp_path, message(), first_offset=1, s3=broken)

    assert published(spark, tmp_path) == [58.09]


def test_each_day_gets_its_own_file(spark, tmp_path):
    next_day = message(event_id=OTHER_ID, recorded_at=1578009600)

    run(spark, tmp_path, message(), next_day)

    files = (tmp_path / DAY).parent.rglob("*.parquet")
    assert sorted(f.parent.name for f in files) == [
        "recorded_date=2020-01-02",
        "recorded_date=2020-01-03",
    ]


def test_starting_clears_only_this_jobs_staging(spark, tmp_path):
    control = tmp_path / "urban-green-control/staging/sensor_readings"
    left_behind = control / "raw/recorded_date=2020-01-02/part-0.parquet"
    someone_elses = control / "smoke_test/part-0.parquet"
    for file in (left_behind, someone_elses):
        file.parent.mkdir(parents=True)
        file.write_bytes(b"x")

    clear_staging(FolderS3(tmp_path))

    assert not left_behind.exists()
    assert someone_elses.exists()
