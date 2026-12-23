#!/bin/sh
# Checks that each key can do its own work and nothing else.
# Leaves nothing behind in the lake.
set -eu

BUCKET=urban-green-lake
URL=http://minio:9000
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

READING="$BUCKET/bronze/readings/_check/check.txt"
HARVEST="$BUCKET/bronze/harvests/_check/check.txt"

allowed mc cp /tmp/check.txt "streaming/$READING"
allowed mc cat "streaming/$READING"
denied mc cp /tmp/check.txt "streaming/$HARVEST"
denied mc cp /tmp/check.txt "streaming/$BUCKET/gold/_check/check.txt"

allowed mc cp /tmp/check.txt "airflow/$HARVEST"
allowed mc cat "airflow/$HARVEST"
denied mc rm "airflow/$HARVEST"
denied mc cat "airflow/$READING"
denied mc cp /tmp/check.txt "airflow/$READING"
denied mc cp /tmp/check.txt "airflow/$BUCKET/silver/_check/check.txt"

allowed mc rm "streaming/$READING"
mc rm "root/$HARVEST" > /dev/null

if [ "$FAILED" -eq 0 ]; then
    echo "Every key does its own work and nothing else."
fi
exit "$FAILED"
