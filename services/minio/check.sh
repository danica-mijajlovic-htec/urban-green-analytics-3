#!/bin/sh

set -eu

mc alias set root http://minio-data-lake:9000 \
    "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" --api S3v4

mc alias set streaming http://minio-data-lake:9000 \
    "$STREAMING_MINIO_ACCESS_KEY" "$STREAMING_MINIO_SECRET_KEY" --api S3v4

mc alias set airflow http://minio-data-lake:9000 \
    "$AIRFLOW_MINIO_ACCESS_KEY" "$AIRFLOW_MINIO_SECRET_KEY" --api S3v4

tmp=$(mktemp -d)
key="smoke-test-${tmp##*/}.txt"

sensor="urban-green-lake/raw/kafka/sensor_readings/$key"
quarantine="urban-green-lake/quarantine/kafka/sensor_readings/$key"
postgres="urban-green-lake/raw/postgres/$key"
economics="urban-green-lake/raw/economics/$key"
checkpoint="urban-green-control/checkpoints/sensor_readings/$key"
watermark="urban-green-control/watermarks/postgres/$key"
streaming_staging="urban-green-control/staging/streaming/$key"
airflow_staging="urban-green-control/staging/airflow/$key"

cleanup() {
    failed=0

    for object in \
        "$sensor" "$quarantine" "$postgres" "$economics" \
        "$checkpoint" "$watermark" \
        "$streaming_staging" "$airflow_staging"; do

        if output=$(mc rm --force "root/$object" 2>&1); then
            continue
        fi

        case "$output" in
            *"Object does not exist"*)
                ;;
            *)
                printf '%s\n' "$output" >&2
                failed=1
                ;;
        esac
    done

    return "$failed"
}

trap cleanup EXIT

printf 'Urban Green MinIO smoke test\n' > "$tmp/input.txt"

roundtrip() {
    target="$1"

    mc cp "$tmp/input.txt" "$target" >/dev/null
    mc ls "${target%/*}/" >/dev/null
    mc cp "$target" "$tmp/output.txt" >/dev/null

    cmp "$tmp/input.txt" "$tmp/output.txt"

    echo "PASS: upload, list and download: $target"
}

denied() {
    if output=$(mc --json "$@" 2>&1); then
        echo "FAIL: operation unexpectedly allowed: $*" >&2
        exit 1
    fi

    if ! printf '%s\n' "$output" | grep -Eiq \
        -e '"code"[[:space:]]*:[[:space:]]*"AccessDenied"' \
        -e '"message"[[:space:]]*:[[:space:]]*"Insufficient permissions to access this path' \
        -e '"message"[[:space:]]*:[[:space:]]*"Access Denied\."'; then
        echo "FAIL: expected authorization denial: $*" >&2
        printf '%s\n' "$output" >&2
        exit 1
    fi

    echo "PASS: access denied: $*"
}

# Allowed operations.
roundtrip "streaming/$sensor"
roundtrip "streaming/$quarantine"
roundtrip "streaming/$checkpoint"
roundtrip "streaming/$streaming_staging"

roundtrip "airflow/$postgres"
roundtrip "airflow/$economics"
roundtrip "airflow/$watermark"
roundtrip "airflow/$airflow_staging"

# Cross-service access must be denied.
denied ls streaming/urban-green-lake/raw/postgres/
denied ls airflow/urban-green-lake/raw/kafka/sensor_readings/

denied cat "streaming/$postgres"
denied cat "airflow/$sensor"

denied cp "$tmp/input.txt" "streaming/$postgres"
denied cp "$tmp/input.txt" "airflow/$sensor"

denied cat "streaming/$watermark"
denied cat "airflow/$checkpoint"

# Published data and watermarks must not be deleted.
denied rm "streaming/$sensor"
denied rm "airflow/$postgres"
denied rm "airflow/$watermark"

# Unrestricted bucket listing must be denied.
denied ls streaming/urban-green-lake/
denied ls airflow/urban-green-lake/

# Administrative operations must be denied.
denied admin user list streaming
denied admin user list airflow

# Temporary files and streaming checkpoints may be deleted.
mc rm "streaming/$streaming_staging"
mc rm "streaming/$checkpoint"
mc rm "airflow/$airflow_staging"

trap - EXIT
cleanup

echo "All MinIO authorization tests passed."
