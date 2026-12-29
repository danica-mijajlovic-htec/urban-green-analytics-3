"""Reads and replaces daily Parquet files, as docs/data-lake.md says"""

from datetime import date

from pyspark.sql import Column, DataFrame


class DailyFiles:
    """A dataset with one Parquet file for each day."""

    def __init__(
        self, root: str, day_name: str, day: Column, file_name: str, staging: str
    ) -> None:
        self.root = root
        self.day_name = day_name
        self.day = day
        self.file_name = file_name
        self.staging = staging

    def days(self, rows: DataFrame) -> list[date]:
        """The days that `rows` belong to."""
        found = rows.select(self.day.alias("day")).distinct().collect()
        return [row["day"] for row in found]

    def read(self, days: list[date], like: DataFrame) -> DataFrame:
        """Read the days that exist, with the column of `like`."""
        files = [
            f"{self.root}/{self.day_name}={day.isoformat()}/{self.file_name}"
            for day in days
        ]
        files = [file for file in files if self._exists(like, file)]
        if not files:
            return like.limit(0)
        return like.sparkSession.read.schema(like.schema).parquet(*files)

    def replace(self, rows: DataFrame) -> None:
        """Replace the file of every day that `rows` belong to.

        Spark can't choose a file's name, so it writes to staging, and
        each file is copied from there. The old file stays until its
        replacement is complete.
        """

        rows.withColumn(self.day_name, self.day).repartition(self.day_name).write.mode(
            "overwrite"
        ).partitionBy(self.day_name).parquet(self.staging)

        spark = rows.sparkSession
        copy = spark._jvm.org.apache.hadoop.fs.FileUtil.copy
        conf = spark._jsc.hadoopConfiguration()
        staging, staging_fs = self._open(rows, self.staging)
        for folder in staging_fs.listStatus(staging):
            if not folder.isDirectory():
                continue
            day = folder.getPath().getName()
            files = [f.getPath() for f in staging_fs.listStatus(folder.getPath())]
            (source,) = [f for f in files if f.getName().endswith(".parquet")]
            target, lake_fs = self._open(rows, f"{self.root}/{day}/{self.file_name}")
            copy(staging_fs, source, lake_fs, target, False, True, conf)
        staging_fs.delete(staging, True)

    def _exists(self, like: DataFrame, file: str) -> bool:
        path, fs = self._open(like, file)
        return fs.exists(path)

    @staticmethod
    def _open(rows: DataFrame, location: str) -> tuple:
        """Hadoop's path and file system for a location."""
        spark = rows.sparkSession
        path = spark._jvm.org.apache.hadoop.fs.Path(location)
        return path, path.getFileSystem(spark._jsc.hadoopConfiguration())
