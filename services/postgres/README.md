# Postgres

The platform's operational database. The API reads and writes it, and later
modules extract from it. In `docker-compose.yaml` the service is called
`app-db`, after its role.

- Image: built from the `Dockerfile` in this folder, on top of `postgres:18`
  (pinned to major version 18).
- Data: stored in the named volume `app-db-data`, so it survives
  `docker compose down`.
- Health check: `pg_isready`, so other services can wait until the database
  accepts connections.
- Schema: created on the first start by the numbered SQL scripts in `init/`.

## Configuration

Credentials and the database name come from `.env` in the repository root.
Copy `.env.example` to `.env` and set your own password before the first start.

| Variable | Purpose |
|---|---|
| `APP_DB_USER` | Database user |
| `APP_DB_PASSWORD` | Password for that user |
| `APP_DB_NAME` | Database name |
| `APP_DB_PORT` | Port on your machine (default `5432`) |

The image reads these only on the first start, when the volume is empty.

## Start

From the repository root:

```
docker compose up -d --build app-db
docker compose ps
```

Wait until the status shows `(healthy)`.

## Connect

**psql** inside the container:

```
docker compose exec app-db psql -U <APP_DB_USER> -d <APP_DB_NAME>
```

**DBeaver** or any other client on your machine:

| Field | Value |
|---|---|
| Host | `localhost` |
| Port | `APP_DB_PORT` (default `5432`) |
| Database | `APP_DB_NAME` |
| Username | `APP_DB_USER` |
| Password | `APP_DB_PASSWORD` |

## Schema

The `Dockerfile` copies `init/` into the image as `/docker-entrypoint-initdb.d`.
On the first start, Postgres runs the `.sql` files in alphabetical order, so
they are numbered:

- `01` to `06`: lookup tables (roles, quality grades, sensor types,
  infrastructure types, growing system types, crop categories)
- `07` to `13`: cities, farms, crops, sensors, harvests, users and the
  user-to-farm assignments, in an order where every referenced table already exists
- `14_indexes.sql`: indexes for foreign keys and expected lookups, each with
  a comment saying why it is there

The design behind the schema is in [`docs/data-model.md`](../../docs/data-model.md).

## Recreate from scratch

The scripts are part of the image and only run when the data volume is empty.
After changing a script, or to start over, rebuild the image and delete the volume:

```
docker compose down -v
docker compose up -d --build app-db
```

`down -v` deletes the volume and **all data in it**.

## Troubleshooting

If a script fails, the container stops. The logs show why:

```
docker compose logs app-db
```