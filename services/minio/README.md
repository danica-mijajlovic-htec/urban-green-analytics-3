# MinIO Data Lake

MinIO provides local S3-compatible object storage for the Urban Green
Analytics Platform. The bucket layout follows the
[data lake design](../../docs/data-lake.md).

## Image

The image is built from the official MinIO and MinIO Client source
repositories because the upstream container images are no longer
publicly available.

The pinned source releases are:

- MinIO: `RELEASE.2025-10-15T17-29-55Z`
- MinIO Client: `RELEASE.2025-08-13T08-35-41Z`

Both binaries are compiled using Go 1.24.8 in a multi-stage Docker build.
The final image includes MinIO, mc and curl.

Locally compiled binaries report a `DEVELOPMENT` version prefix.
Their release timestamps and commit identifiers identify the pinned
source versions.

MinIO is no longer maintained and is intended for local development only.

## Startup

Configure the MinIO variables documented in `.env.example` in the local
`.env` file. Use distinct access keys and strong secret keys.

From the repository root, run:

```bash
docker compose up -d
docker compose wait minio-data-lake-setup
```

Alternatively, start only the data lake and its initialization service:

```bash
docker compose up -d minio-data-lake-setup
docker compose wait minio-data-lake-setup
```

Docker Compose builds the pinned image automatically.

The `minio-data-lake-setup` service waits for MinIO to become healthy,
creates the buckets, configures policies and provisions the service
users. It exits with status code 0 after successful initialization.

Running the setup again with the same configuration preserves the
desired bucket, user and policy state.

## Buckets

| Bucket | Purpose |
| --- | --- |
| `urban-green-lake` | Raw business datasets and quarantined sensor messages |
| `urban-green-control` | Checkpoints, watermarks and temporary pipeline output |

Both buckets are private.

## Endpoints

| Endpoint | Purpose |
| --- | --- |
| `http://minio-data-lake:9000` | S3 API within the Docker network |
| `http://localhost:9000` | S3 API from the host |
| `http://localhost:9001` | Web console |

Host ports can be overridden using `MINIO_API_PORT` and
`MINIO_CONSOLE_PORT`. Both ports are bound to localhost.

Check server readiness with:

```bash
curl -I http://localhost:9000/minio/health/ready
```

## Credentials and permissions

All credentials are supplied through `.env`.

| Identity | Access key variable | Secret key variable |
| --- | --- | --- |
| Root | `MINIO_ROOT_USER` | `MINIO_ROOT_PASSWORD` |
| Streaming | `STREAMING_MINIO_ACCESS_KEY` | `STREAMING_MINIO_SECRET_KEY` |
| Airflow | `AIRFLOW_MINIO_ACCESS_KEY` | `AIRFLOW_MINIO_SECRET_KEY` |

Root credentials are reserved for administration and initialization.
Pipeline services must use their own credentials.

### Streaming policy

Read and write access:

- `urban-green-lake/raw/kafka/sensor_readings/`
- `urban-green-lake/quarantine/kafka/sensor_readings/`
- `urban-green-control/checkpoints/sensor_readings/`
- `urban-green-control/staging/streaming/`

Delete access is restricted to streaming checkpoints and staging objects.

### Airflow policy

Read and write access:

- `urban-green-lake/raw/postgres/`
- `urban-green-lake/raw/economics/`
- `urban-green-control/watermarks/postgres/`
- `urban-green-control/staging/airflow/`

Delete access is restricted to Airflow staging objects.

Neither pipeline user can delete published raw data, access the other
pipeline's prefixes or administer MinIO. Bucket listing is restricted
to the assigned prefixes.

## Inspecting the lake

Open `http://localhost:9001` and sign in with the root credentials
to browse buckets and objects.

Alternatively, use the bundled MinIO Client from a temporary container:

```bash
docker compose run --rm --no-deps --entrypoint sh minio-data-lake-setup -c '
    mc alias set local http://minio-data-lake:9000 \
        "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
    mc ls local
    mc ls --recursive local/urban-green-lake
'
```

User and policy administration is performed through mc.

## Verification

Run the initialization again to verify repeatability:

```bash
docker compose run --rm --no-deps minio-data-lake-setup
```

Run the authorization smoke tests:

```bash
docker compose run --rm --no-deps \
    -v "$PWD/services/minio/check.sh:/setup/check.sh:ro" \
    --entrypoint sh minio-data-lake-setup /setup/check.sh
```

The tests verify uploads, downloads, byte-for-byte file equality,
prefix-scoped listing, cross-service access rejection, administrative
access rejection and object deletion permissions.

Negative tests verify authorization-denied responses rather than
accepting arbitrary command failures. The script removes its test
objects after execution.

## Persistence

MinIO stores its data in a Docker named volume, `minio_data`, mounted
at `/data`.

A normal shutdown and restart preserves the data:

```bash
docker compose down
docker compose up -d
```

Do not use `docker compose down -v` unless intentionally deleting the
project's named volumes, including the MinIO and PostgreSQL data.
