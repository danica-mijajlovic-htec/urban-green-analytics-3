#!/bin/sh
# Checks that each service key can do its job and nothing more.
set -eu

mc alias set root http://minio-data-lake-storage:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
mc alias set streaming http://minio-data-lake-storage:9000 "$STREAMING_MINIO_ACCESS_KEY" "$STREAMING_MINIO_SECRET_KEY" >/dev/null
mc alias set airflow http://minio-data-lake-storage:9000 "$AIRFLOW_MINIO_ACCESS_KEY" "$AIRFLOW_MINIO_SECRET_KEY" >/dev/null

K=urban-green-lake/raw/kafka/sensor_readings/policy-check.txt
P=urban-green-lake/raw/postgres/policy-check.txt
trap 'mc rm --force "root/$K" "root/$P" >/dev/null 2>&1 || true' EXIT

allowed() { "$@" >/dev/null 2>&1 || { echo "FAIL, should work: $*"; exit 1; }; }

denied() {
  local output

  if output=$("$@" 2>&1 >/dev/null); then
    echo "FAIL, should be denied: $*"
    exit 1
  fi

  case "$output" in
    *AccessDenied*|*"Access Denied"*|*"Insufficient permissions"*)
      ;;
    *)
      echo "FAIL, expected access denied but got another error: $*"
      printf '%s\n' "$output"
      exit 1
      ;;
  esac
}

echo test > /tmp/up.txt
allowed mc cp /tmp/up.txt "streaming/$K"
allowed mc cp "streaming/$K" /tmp/down.txt
allowed [ "$(cat /tmp/down.txt)" = test ]
allowed mc cp /tmp/up.txt "airflow/$P"
denied mc cp /tmp/up.txt "streaming/$P"
denied mc cp /tmp/up.txt "airflow/$K"
denied mc cat "streaming/$P"
denied mc rm "streaming/$K"
denied mc rm "airflow/$P"

echo "MinIO policy check passed"
