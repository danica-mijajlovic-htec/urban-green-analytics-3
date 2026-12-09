# PostgreSQL

PostgreSQL is the operational database of the Urban Green Analytics Platform.
It stores farm metadata, sensors, crops, harvest logs, API users, roles and
user permissions.

The service uses a custom Docker image based on the official PostgreSQL 17
image. The database initialization scripts are included in the image at
build time.

## Service overview

| Setting | Value |
| --- | --- |
| Compose service | `postgres-operational` |
| Container name | `urban-green-postgres-operational` |
| Base image | `postgres:17` |
| Custom image | `urban-green-postgres-operational:17` |
| Internal port | `5432` |
| Named volume | `postgres_operational_data` |

## Directory structure

```text
services/postgres/
  Dockerfile
  README.md
  sqlscripts/
    001_reference_tables.sql
    002_operational_tables.sql
    003_indexes.sql
```

The Dockerfile defines the custom PostgreSQL image and copies the SQL scripts
into the PostgreSQL initialization directory.

## Configuration

Copy `.env.example` to `.env` in the repository root if it does not already
exist:

```bash
cp .env.example .env
```

Configure the following environment variables:

| Variable | Description |
| --- | --- |
| `POSTGRES_DB` | Database name |
| `POSTGRES_USER` | Initial database user |
| `POSTGRES_PASSWORD` | Database password |
| `POSTGRES_PORT` | Host port (defaults to 5432) |

Set a local development password before starting the service.

The `.env` file must never be committed to the repository.

## Starting the database

Run the following commands from the repository root:

```bash
docker compose up -d --build --wait postgres-operational
docker compose ps postgres-operational
```

The database is ready to accept connections when the service reports
`healthy`.

The `--build` option builds the custom image with the current initialization
scripts. The `--wait` option waits for the service to become healthy.

## Connecting to the database

### DBeaver

Create a PostgreSQL connection using the following settings:

| Setting | Value |
| --- | --- |
| Host | `localhost` |
| Port | Value of `POSTGRES_PORT` (defaults to 5432) |
| Database | Value of `POSTGRES_DB` |
| Username | Value of `POSTGRES_USER` |
| Password | Value of `POSTGRES_PASSWORD` |

Use the corresponding values from `.env`.

The database port is bound to `127.0.0.1`, restricting published port
access to the local machine.

Other services on the Docker Compose network connect using the hostname
`postgres-operational` and port `5432`.

### psql

The PostgreSQL command-line client is available inside the container:

```bash
docker compose exec postgres-operational sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Useful psql commands:

- `\dt` — list tables.
- `\d farms` — describe the farms table.
- `\d user_permissions` — describe the user permissions table.
- `\di` — list indexes.
- `\pset pager off` — disable the output pager.
- `\q` — exit psql.

## Schema initialization

The schema follows the operational data model documented in
[docs/data-model.md](../../docs/data-model.md) and
[docs/data-model.dbml](../../docs/data-model.dbml).

The Dockerfile copies the SQL scripts from `sqlscripts/` into
`/docker-entrypoint-initdb.d/` when the image is built.

The PostgreSQL image entrypoint executes these scripts in alphabetical
