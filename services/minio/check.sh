#!/bin/sh
# Checks that each key can do its own work and nothing else.
# Leaves nothing behind in the lake.
set -eu

URL=http://minio-data-lake:9000
FAILED=0

mc alias set root "$URL" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" > /dev/null
mc alias set streaming "$URL" "$STREAMING_LAKE_ACCESS_KEY" "$STREAMING_LAKE_SECRET_KEY" > /dev/null
mc alias set airflow "$URL" "$AIRFLOW_LAKE_ACCESS_KEY" "$AIRFLOW_LAKE_SECRET_KEY" > /dev/null
echo "check" > /tmp/check.txt

allowed() {
    if "$@" > /tmp/out.txt 2>&1; then
        echo "ok    allowed: $*"
    else
        echo "WRONG should be allowed: $*"
        cat /tmp/out.txt
        FAILED=1
    fi
}

denied() {
    if "$@" > /tmp/out.txt 2>&1; then
        echo "WRONG should be denied: $*"
        FAILED=1
    elif grep -qiE "access denied|insufficient permissions" /tmp/out.txt; then
        echo "ok    denied:  $*"
    else
        echo "WRONG failed for another reason: $*"
        cat /tmp/out.txt
        FAILED=1
    fi
}

LAKE=urban-green-lake
CONTROL=urban-green-control
READINGS="$LAKE/raw/kafka/sensor_readings/_check/check.txt"
QUARANTINE="$LAKE/quarantine/kafka/sensor_readings/_check/check.txt"
CHECKPOINT="$CONTROL/checkpoints/sensor_readings/_check/check.txt"
TABLES="$LAKE/raw/postgres/_check/check.txt"
ECONOMICS="$LAKE/raw/economics/_check/check.txt"
WATERMARK="$CONTROL/watermarks/postgres/_check/check.txt"
STAGING="$CONTROL/staging/postgres/_check/check.txt"

allowed mc cp /tmp/check.txt "streaming/$READINGS"
allowed mc cat "streaming/$READINGS"
allowed mc cp /tmp/check.txt "streaming/$QUARANTINE"
allowed mc cp /tmp/check.txt "streaming/$CHECKPOINT"
allowed mc rm "streaming/$CHECKPOINT"
allowed mc ls "streaming/$LAKE/raw/kafka/sensor_readings/"
denied mc ls "streaming/$LAKE/raw/postgres/"
denied mc ls "streaming/$CONTROL/watermarks/postgres/"
denied mc rm "streaming/$READINGS"
denied mc cp /tmp/check.txt "streaming/$TABLES"
denied mc cp /tmp/check.txt "streaming/$WATERMARK"

allowed mc cp /tmp/check.txt "airflow/$TABLES"
allowed mc cat "airflow/$TABLES"
allowed mc cp /tmp/check.txt "airflow/$ECONOMICS"
allowed mc cp /tmp/check.txt "airflow/$WATERMARK"
allowed mc cp /tmp/check.txt "airflow/$STAGING"
allowed mc rm "airflow/$STAGING"
allowed mc ls "airflow/$LAKE/raw/postgres/"
denied mc ls "airflow/$LAKE/raw/kafka/sensor_readings/"
denied mc ls "airflow/$CONTROL/checkpoints/sensor_readings/"
denied mc rm "airflow/$TABLES"
denied mc cat "airflow/$READINGS"
denied mc cp /tmp/check.txt "airflow/$READINGS"
denied mc cp /tmp/check.txt "airflow/$CHECKPOINT"

for file in "$READINGS" "$QUARANTINE" "$TABLES" "$ECONOMICS" "$WATERMARK"; do
    mc rm "root/$file" > /dev/null
done

if [ "$FAILED" -eq 0 ]; then
    echo "Every key does its own work and nothing else."
fi
exit "$FAILED"
