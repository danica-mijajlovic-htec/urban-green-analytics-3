# MinIO, the data lake

MinIO is an object store with the same API as Amazon S3. It holds the data lake: the sensor
readings, the tables extracted from Postgres and the economics files. The layout of the lake
is described in `docs/data-lake.md`.

| Bucket | What it holds |
| --- | --- |
| `urban-green-lake` | The data: `raw/` and `quarantine/` |
| `urban-green-control` | Checkpoints, watermarks and temporary output of the pipelines |

## The image

MinIO is no longer maintained and its images were removed from Docker Hub and Quay. The
`Dockerfile` here builds the server and its client, `mc`, from the source code of their last
releases. Both versions are pinned at the top of the file. The first build takes a few minutes,
later ones use the cache.

## Starting it

Copy the MinIO and data lake variables from `.env.example` to `.env`, give every password its
own strong value, and run:

```
docker compose up -d
```

Two services start:

| Service | What it does |
| --- | --- |
| `minio-data-lake` | The server. Its data is in the `minio-data-lake_data` volume, so it survives `docker compose down`. |
| `minio-data-lake-setup` | Waits until `minio-data-lake` is healthy, runs `setup.sh` and exits. |

`setup.sh` creates both buckets, and a policy and a user for each service. It runs on every
`up`. The data in the lake stays as it is.

`docker compose down -v` deletes the volume and everything in the lake.

| Port | What it is for |
| --- | --- |
| 9000 | The S3 API, which services use. Inside Docker the address is `http://minio-data-lake:9000`. |
| 9001 | The web console, which people use. |

Both ports are open only to your own machine, not to the network it is on.

## The keys

| Key | Who uses it |
| --- | --- |
| `MINIO_ROOT_USER` | `minio-data-lake-setup`, and you for administration. No other service may use it. |
| `STREAMING_LAKE_ACCESS_KEY` | The streaming job, which lands the sensor readings |
| `AIRFLOW_LAKE_ACCESS_KEY` | Airflow, which lands the Postgres tables and economics files |

The root key can do everything. The other two can do only this:

| Key | Where | What |
| --- | --- | --- |
| Streaming | lake: `raw/kafka/sensor_readings/`, `quarantine/kafka/sensor_readings/` | read, write |
| Streaming | control: `checkpoints/sensor_readings/`, `staging/sensor_readings/` | read, write, delete |
| Airflow | lake: `raw/postgres/`, `raw/economics/` | read, write |
| Airflow | control: `watermarks/postgres/` | read, write |
| Airflow | control: `staging/postgres/` | read, write, delete |

- Neither key can delete from the lake. A rerun writes over the same object, which needs no
  right to delete. Only temporary output and checkpoints are cleaned up.
- Each key can list only the folders in the table above. It can't see the names of the files
  of the other service.
- The streaming key can also list the exact root prefixes
  `raw/kafka/sensor_readings`, `quarantine/kafka/sensor_readings` and
  `checkpoints/sensor_readings`, and has `s3:GetObject` permission on those exact
  object keys. Spark's S3A connector requires this access to check path status
  and discover partitions and checkpoints. This does not grant access to unrelated
  dataset prefixes or permission to delete published lake objects.

The policies are in `policies/`.

To change a secret key, change it in `.env` and run `docker compose up -d minio-data-lake-setup`. If you
change the name of an access key, the old user stays until you remove it with
`mc admin user remove`.

To check that each key can do its own work and nothing else:

```
docker compose run --rm --entrypoint sh minio-data-lake-setup /setup/check.sh
```

## Looking at the lake with mc

`mc` is already in the `minio-data-lake` container. Sign in once after the container is created:

```
docker compose exec minio-data-lake sh -c \
  'mc alias set root http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"'
```

Then:

```
docker compose exec minio-data-lake mc ls --recursive root/urban-green-lake
docker compose exec minio-data-lake mc admin user list root
docker compose exec minio-data-lake mc admin policy list root
```

Upload a file, download it and remove it:

```
docker compose exec -T minio-data-lake mc pipe root/urban-green-lake/test/readme.md < README.md
docker compose exec -T minio-data-lake mc cat root/urban-green-lake/test/readme.md > /tmp/readme.md
docker compose exec minio-data-lake mc rm root/urban-green-lake/test/readme.md
```

## Looking at the lake in the console

Open http://localhost:9001 and sign in with `MINIO_ROOT_USER` and `MINIO_ROOT_PASSWORD` from
your `.env`. The console can browse, upload and download files. Users and policies are managed
with `mc`.
