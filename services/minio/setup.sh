#!/bin/bash
set -euo pipefail

add_user() {
    local policy=$1 access_key=$2 secret_key=$3
    mc admin policy create lake "$policy" "/setup/policies/$policy.json"
    mc admin user add lake "$access_key" "$secret_key"
    # mc fails when a policy is already attached, so attach only when it's missing.
    if ! mc admin user info --json lake "$access_key" | grep -Eq "\"policyName\": ?\"$policy\""; then
        mc admin policy attach lake "$policy" --user "$access_key"
    fi
}

mc alias set lake http://minio-lake-storage:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
mc mb --ignore-existing lake/urban-green-lake lake/urban-green-control

add_user ingestion "$INGESTION_MINIO_ACCESS_KEY" "$INGESTION_MINIO_SECRET_KEY"
add_user airflow "$AIRFLOW_MINIO_ACCESS_KEY" "$AIRFLOW_MINIO_SECRET_KEY"