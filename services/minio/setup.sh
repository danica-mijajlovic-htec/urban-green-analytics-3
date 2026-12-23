#!/bin/sh
# Creates the data lake described in docs/data-lake.md. Safe to run repeatedly.
set -eu

mc alias set local http://minio-data-lake-storage:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

mc mb --ignore-existing local/urban-green-lake
mc mb --ignore-existing local/urban-green-control

add_service() {  # $1 = policy, $2 = access key, $3 = secret key
  mc admin user add local "$2" "$3"
  mc admin policy create local "$1" "/setup/policies/$1.json"
  # attach fails if already attached, so check first
  case "$(mc admin user info local "$2")" in
    *"PolicyName: $1"*) ;;
    *) mc admin policy attach local "$1" --user "$2" ;;
  esac
}

add_service streaming "$STREAMING_MINIO_ACCESS_KEY" "$STREAMING_MINIO_SECRET_KEY"
add_service airflow "$AIRFLOW_MINIO_ACCESS_KEY" "$AIRFLOW_MINIO_SECRET_KEY"

echo "MinIO setup complete"
