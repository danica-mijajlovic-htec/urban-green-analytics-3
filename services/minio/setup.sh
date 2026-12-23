#!/bin/sh
# Creates the buckets of the data lake (docs/data-lake.md).
# Runs on every `docker compose up` and changes nothing that already exists.

set -eu

mc alias set lake http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

mc mb --ignore-existing lake/urban-green-lake
mc mb --ignore-existing lake/urban-green-control