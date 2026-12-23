#!/bin/sh

set -eu

if [ "$STREAMING_MINIO_ACCESS_KEY" = "$AIRFLOW_MINIO_ACCESS_KEY" ] ||
    [ "$STREAMING_MINIO_ACCESS_KEY" = "$MINIO_ROOT_USER" ] ||
    [ "$AIRFLOW_MINIO_ACCESS_KEY" = "$MINIO_ROOT_USER" ]; then
    echo "MinIO access keys must be distinct." >&2
    exit 1
fi

attach_policy() {
    policy="$1"
    user="$2"

    if output=$(mc admin policy attach local "$policy" --user "$user" 2>&1); then
        printf '%s\n' "$output"
    else
        case "$output" in
            *"Specified policy update has no net effect"*)
                printf 'Policy %s is already attached to %s.\n' "$policy" "$user"
                ;;
            *)
                printf '%s\n' "$output" >&2
                return 1
                ;;
        esac
    fi
}

mc alias set local http://minio-data-lake:9000 \
    "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

mc mb --ignore-existing local/urban-green-lake
mc mb --ignore-existing local/urban-green-control

mc admin policy create local streaming-policy /setup/policies/streaming.json
mc admin policy create local airflow-policy /setup/policies/airflow.json

mc admin user add local \
    "$STREAMING_MINIO_ACCESS_KEY" "$STREAMING_MINIO_SECRET_KEY"

mc admin user add local \
    "$AIRFLOW_MINIO_ACCESS_KEY" "$AIRFLOW_MINIO_SECRET_KEY"

attach_policy streaming-policy "$STREAMING_MINIO_ACCESS_KEY"
attach_policy airflow-policy "$AIRFLOW_MINIO_ACCESS_KEY"
