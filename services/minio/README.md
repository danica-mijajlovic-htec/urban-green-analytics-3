# MinIO

MinIO is the object store that holds the data lake. It speaks the same API as Amazon S3. The buckets
and paths follow the design in [`docs/data-lake.md`](../../docs/data-lake.md).

## Files

| File | What it does |
|---|---|
| `Dockerfile` | Builds MinIO and its client `mc` from pinned release tags |
| `setup.sh` | Creates the buckets, policies and access keys |
| `policies/` | What each access key may do, one file per key |

MinIO no longer publishes images that can be pulled without an account, so the image is built from
source. The first build takes a few minutes.

## Start the lake

Copy the MinIO and lake variables from `.env.example` to `.env`, set your own passwords, and run from
the repository root:

```bash
docker compose up -d --build
docker compose ps -a minio-data-lake minio-data-lake-setup
```

`minio-data-lake` should be `healthy` and `minio-data-lake-setup` should be `Exited (0)`. `minio-data-lake-setup` waits for MinIO,
does its work and stops. It runs on every `up`, and running it again leaves the same result.

| Address | What it is |
|---|---|
| `http://localhost:9000` | S3 API, for programs. Inside Docker it is `http://minio-data-lake:9000`. |
| `http://localhost:9001` | Web console, for people |

Data is kept in the `minio-data-lake_data` volume. It survives `docker compose down`, but
`docker compose down -v` deletes it, together with the Postgres data.

## Buckets

| Bucket | What it holds |
|---|---|
| `urban-green-lake` | Raw data and quarantined sensor messages |
| `urban-green-control` | Checkpoints, watermarks and temporary files of the pipelines |

## Access keys

| Key | Variables | Reads and writes | Reads, writes and deletes |
|---|---|---|---|
| Streaming job | `STREAMING_LAKE_*` | `raw/kafka/`, `quarantine/kafka/` | `checkpoints/sensor_readings/`, `staging/streaming/` |
| Airflow | `AIRFLOW_LAKE_*` | `raw/postgres/`, `raw/economics/`, `watermarks/postgres/` | `staging/airflow/` |
| Root | `MINIO_ROOT_*` | everything | everything |

`raw/` and `quarantine/` are in `urban-green-lake`, the other folders are in `urban-green-control`.
No service can delete files from `urban-green-lake`, but it can replace files in its own folders. The
root user is only for administering MinIO, and no service uses it.

To give a new service a key, add a policy file, its two variables in `.env.example` and
`docker-compose.yaml`, and an `add_key` line in `setup.sh`.

## Look at the lake

**In the console:** open http://localhost:9001 and log in with `MINIO_ROOT_USER` and
`MINIO_ROOT_PASSWORD`. The console only shows buckets and files. Users and policies are managed with
`mc`.

**With `mc`:** open a shell that has it:

```bash
docker compose run --rm --entrypoint sh minio-data-lake-setup
```

In that shell, connect as root and try it out:

```bash
mc alias set lake http://minio-data-lake:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
mc ls --recursive lake                                    # list everything

echo hello > test.txt
mc cp test.txt lake/urban-green-lake/raw/kafka/test.txt   # upload
mc cp lake/urban-green-lake/raw/kafka/test.txt copy.txt   # download
mc rm lake/urban-green-lake/raw/kafka/test.txt            # clean up

mc admin user list lake                                   # list the keys
exit
```

## If something fails

```bash
docker compose logs minio-data-lake-setup
```

- `variable is not set`, shown by `docker compose up`: a variable from `.env.example` is missing in
  `.env`.
- `Access Denied`: the key's policy doesn't allow that path. See the table above.