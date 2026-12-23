# MinIO, the data lake

MinIO is an object store with the same API as Amazon S3. It holds the data lake: the sensor
readings, the tables copied from Postgres and the finance files. The layout of the lake is
described in `docs/data-lake.md`.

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
| `minio` | The server. Its data is in the `minio_data` volume, so it survives `docker compose down`. |
| `minio-setup` | Waits until `minio` is healthy, runs `setup.sh` and exits. |

`setup.sh` creates the bucket `urban-green-lake`, and a policy and a user for each service. It
runs on every `up`. What already exists stays as it is.

`docker compose down -v` deletes the volume and everything in the lake.

| Port | What it is for |
| --- | --- |
| 9000 | The S3 API, which services use. Inside Docker the address is `http://minio:9000`. |
| 9001 | The web console, which people use. |

## The keys

| Key | Who uses it | What it may do |
| --- | --- | --- |
| `MINIO_ROOT_USER` | `minio-setup`, and you for administration | Everything. No other service may use it. |
| `STREAMING_LAKE_ACCESS_KEY` | The streaming job | Read, write and delete in `bronze/readings/` and `bronze/readings_rejected/`. |
| `AIRFLOW_LAKE_ACCESS_KEY` | Airflow | Read and write in the rest of `bronze/`. It can't delete. |

- The streaming job may delete because a rerun replaces the folder of a batch. Airflow writes
  over the same file, which needs no right to delete.
- Both keys can list the names of all files in `bronze/`, but read only their own files.
- Neither key can reach `silver/` or `gold/`.

The policies are in `policies/`. `setup.sh` puts the name of the bucket in place of
`__BUCKET__`.

To change a secret key, change it in `.env` and run `docker compose up -d minio-setup`. If you
change the name of an access key, the old user stays until you remove it with
`mc admin user remove`.

To check that each key can do its own work and nothing else:

```
docker compose run --rm --entrypoint sh minio-setup /setup/check.sh
```

## Looking at the lake with mc

`mc` is already in the `minio` container. Sign in once after the container is created:

```
docker compose exec minio sh -c \
  'mc alias set root http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"'
```

Then:

```
docker compose exec minio mc ls --recursive root/urban-green-lake
docker compose exec minio mc admin user list root
docker compose exec minio mc admin policy list root
```

Upload a file, download it and remove it:

```
docker compose exec -T minio mc pipe root/urban-green-lake/test/readme.md < README.md
docker compose exec -T minio mc cat root/urban-green-lake/test/readme.md > /tmp/readme.md
docker compose exec minio mc rm root/urban-green-lake/test/readme.md
```

## Looking at the lake in the console

Open http://localhost:9001 and sign in with `MINIO_ROOT_USER` and `MINIO_ROOT_PASSWORD` from
your `.env`. The console can browse, upload and download files. Users and policies are managed
with `mc`.
