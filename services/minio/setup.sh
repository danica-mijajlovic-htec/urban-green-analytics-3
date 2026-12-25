#!/bin/sh
# Creates the lake: its buckets, and a policy and a user for each
# service. Runs on every `docker compose up`, so every step can be
# repeated.
set -eu

mc alias set lake http://minio-data-lake:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
mc mb --ignore-existing lake/urban-green-lake lake/urban-green-control

# add_service <policy name> <access key> <secret key>
add_service() {
    mc admin policy create lake "$1" "/setup/policies/$1.json"
    mc admin user add lake "$2" "$3"
    # Attaching a policy that is already attached is an error in mc.
    if ! mc admin user info lake "$2" --json | grep -q "\"policyName\": *\"$1\""; then
        mc admin policy attach lake "$1" --user "$2"
    fi
}

add_service streaming "$STREAMING_LAKE_ACCESS_KEY" "$STREAMING_LAKE_SECRET_KEY"
add_service airflow "$AIRFLOW_LAKE_ACCESS_KEY" "$AIRFLOW_LAKE_SECRET_KEY"

echo "The lake is ready."
