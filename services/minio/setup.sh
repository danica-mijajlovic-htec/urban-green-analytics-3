#!/bin/sh
# Creates the buckets, policies and access keys of the data lake (docs/data-lake.md).
# Runs on every `docker compose up`. Running it again leaves the same result.
set -eu

mc alias set lake http://minio-data-lake:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

mc mb --ignore-existing lake/urban-green-lake
mc mb --ignore-existing lake/urban-green-control

add_key() { 
    policy=$1 access_key=$2 secret_key=$3
    mc admin policy create lake $policy "/policies/$policy.json"
    mc admin user add lake "$access_key" "$secret_key"

    if ! mc admin user info lake "$access_key" --json | grep -q "\"policyName\": *\"$policy\""; then 
        mc admin policy attach lake "$policy" --user "$access_key"
    fi
}

add_key streaming "$STREAMING_LAKE_ACCESS_KEY" "$STREAMING_LAKE_SECRET_KEY"
add_key airflow "$AIRFLOW_LAKE_ACCESS_KEY" "$AIRFLOW_LAKE_SECRET_KEY"