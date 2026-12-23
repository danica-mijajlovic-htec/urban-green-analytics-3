# MinIO

The data lake of the platform: S3-compatible object storage that follows the layout in
`docs/data-lake.md`.

## Start

1. Set the MinIO variables in your `.env`, as listed in `.env.example`.
2. Start it from the repository root:

   ```bash
   docker compose up -d
   docker compose ps -a
   ```

`minio-lake-storage` should be `healthy` and `minio-setup` should have exited with code 0.
`minio-setup` creates the buckets, policies and users on every `up`.

The buckets are `urban-green-lake` for data and `urban-green-control` for pipeline state.
Data is kept in the `minio-lake-storage_data` volume. `docker compose down -v` deletes it.

## Look at the lake

Web console: `http://localhost:9001` (`MINIO_CONSOLE_PORT`), with the root user. It only
browses buckets and files.

With `mc`, open a shell in the container and connect:

```bash
docker compose exec minio-lake-storage bash
mc alias set lake http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
mc ls --recursive lake
```

`mc cp` uploads and downloads files.

Services connect to `http://minio-lake-storage:9000`. From your computer the S3 API is at
`http://localhost:9000` (`MINIO_API_PORT`). Both ports only accept local connections.

## Keys

| Key | Variables | Read and write | Also delete |
| --- | --- | --- | --- |
| Streaming job | `INGESTION_MINIO_ACCESS_KEY`, `INGESTION_MINIO_SECRET_KEY` | `raw/kafka/sensor_readings/`, `quarantine/kafka/sensor_readings/` | `checkpoints/sensor_readings/`, `staging/ingestion/` |
| Airflow | `AIRFLOW_MINIO_ACCESS_KEY`, `AIRFLOW_MINIO_SECRET_KEY` | `raw/postgres/`, `raw/economics/`, `watermarks/postgres/` | `staging/airflow/` |

`raw/` and `quarantine/` are in `urban-green-lake`, the rest in `urban-green-control`. The
folders in the last column can be read, written and deleted.

The root user (`MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`) is only for administration.

The permissions are in `policies/`. After changing them or a secret, run
`docker compose up -d --build`. Changing an access key creates a new user and keeps the old
one, so remove the old one with `mc admin user remove`.

## Image and limitations

MinIO is no longer maintained and publishes no images. The `Dockerfile` builds the last
release from its source code.

- The first build takes several minutes and needs the source to stay available.
- Known security issues will not be fixed, so MinIO must not be exposed to a network.
