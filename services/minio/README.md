# MinIO data lake

S3-compatible object storage for the data lake. The layout is described in
[docs/data-lake.md](../../docs/data-lake.md).

## Start

Set the MinIO variables listed in `.env.example` in your `.env`, then run:

```bash
docker compose up -d
```

`minio-setup` creates the buckets, users and policies, then exits. It is safe to
run again. Data is kept in the `minio_data` volume and survives
`docker compose down` (`down -v` deletes it).

## Web console

Open http://localhost:9001 and sign in with the root account. Use it to browse,
upload and download objects. The S3 API is on http://localhost:9000.

## mc

```bash
docker compose exec minio sh
mc alias set local http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
mc ls local
echo hello > /tmp/hello.txt
mc cp /tmp/hello.txt local/urban-green-lake/hello.txt
mc cp local/urban-green-lake/hello.txt /tmp/copy.txt
mc rm local/urban-green-lake/hello.txt
```

## Keys

| Key (variable prefix) | Used by | Allowed |
| --- | --- | --- |
| `MINIO_ROOT_*` | Administration only | Everything |
| `STREAMING_MINIO_*` | Streaming job | Read and write sensor raw and quarantine data; read, write and delete its checkpoints and `staging/sensor_stream/` |
| `AIRFLOW_MINIO_*` | Airflow batch pipelines | Read and write PostgreSQL and economics raw data and PostgreSQL watermarks; read, write and delete `staging/postgres_extract/` |

Neither service key can delete business data. Policies are in `policies/`.
After changing them, run `docker compose up -d --build`.

## Check the policies

```bash
docker compose run --rm --entrypoint sh minio-setup /setup/check.sh
```

## Image

MinIO is no longer maintained and its official images can no longer be pulled.
We use `ghcr.io/coollabsio/minio`, a third-party build of the last release,
pinned by tag and digest. It is for local development only.
