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

The `--build` option ensures that changes to the initialization scripts
are included in the Docker image. The `--wait` option waits for the
service to become healthy.

## Connecting to the database

### DBeaver

Create a PostgreSQL connection using the following settings:

| Setting | Value |
| --- | --- |
| Host | `localhost` |
| Port | `POSTGRES_PORT` |
| Database | `POSTGRES_DB` |
| Username | `POSTGRES_USER` |
| Password | `POSTGRES_PASSWORD` |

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
- `\q` — exit psql.

## Schema initialization

The schema follows the operational data model documented in
[docs/data-model.md](../../docs/data-model.md).

The Dockerfile copies the SQL scripts from `sqlscripts/` into
`/docker-entrypoint-initdb.d/` when the image is built.

The PostgreSQL image entrypoint executes these scripts in alphabetical
order when the database data directory is initialized for the first time.

| Script | Purpose |
| --- | --- |
| `001_reference_tables.sql` | Creates six lookup tables and the cities table |
| `002_operational_tables.sql` | Creates six operational tables and their relationships |
| `003_indexes.sql` | Creates foreign key indexes, partial unique indexes and an index for incremental harvest extraction |

Each script runs within a transaction.

The schema contains 13 tables. Each table has:

- A `BIGINT GENERATED ALWAYS AS IDENTITY` primary key.
- Non-null `created_at` and `updated_at` timestamps stored as epoch seconds.
- A non-null `is_deleted` flag that defaults to false.

Primary keys, foreign keys, unique constraints, partial unique indexes
and check constraints enforce the integrity rules defined by the
operational data model.

The initialization scripts create empty tables. Loading source data is
handled separately.

### User permissions

User roles and farm access are represented by the `user_permissions` table.

Each permission references a user and a role, with an optional reference
to a farm.

- Farm-specific permissions have a non-null `farm_id`.
- Global permissions have a null `farm_id`.

Two partial unique indexes prevent duplicate role assignments:

- `(user_id, role_id, farm_id)` where `farm_id IS NOT NULL`.
- `(user_id, role_id)` where `farm_id IS NULL`.

This allows a user to hold different roles across multiple farms while
preventing duplicate permission records.

### Soft deletion

Records are logically deleted by setting `is_deleted` to true.

Unique constraints and partial unique indexes include soft-deleted rows.
Where a unique value already exists in a deleted record, the existing
record should be restored rather than recreated with the same unique value.

## Indexing strategy

The indexing strategy is intentionally minimal to avoid unnecessary
storage overhead and index maintenance costs.

Primary keys and unique constraints automatically create indexes.
Additional indexes are defined only where required by the data model
or current platform requirements.

The `003_indexes.sql` script defines:

- **12 foreign key indexes** — support joins, relationship lookups and
  referential integrity checks.
- **2 partial unique indexes** — enforce the uniqueness of global and
  farm-specific role assignments in `user_permissions`.
- **1 incremental extraction index** — indexes `harvests.updated_at`
  to support the extraction of new and modified harvest records into
  analytical storage.

The `harvests.updated_at` index includes soft-deleted records so that
downstream pipelines can detect deletions.

Additional performance indexes should be introduced only when actual
query patterns and measured performance justify them.

The index definitions are available in
[sqlscripts/003_indexes.sql](sqlscripts/003_indexes.sql).

## Data persistence

Database files are stored in the `postgres_operational_data` named volume.

Removing and recreating the container does not remove the stored data:

```bash
docker compose down
docker compose up -d --wait postgres-operational
```

Initialization scripts are not executed again when the database has
already been initialized.

Rebuilding the Docker image does not remove existing data or apply
schema changes to an initialized database.

## Recreating the database

Changes to the initialization scripts require rebuilding the custom
Docker image.

To recreate only the operational database from scratch, run:

```bash
docker compose stop postgres-operational
docker compose rm -f postgres-operational
docker volume rm urban-green_postgres_operational_data
docker compose up -d --build --wait postgres-operational
```

**Warning:** Removing the PostgreSQL data volume permanently deletes
all data stored in the operational database. Only perform this operation
when the existing data can safely be discarded.

On the next startup, PostgreSQL initializes an empty database and executes
all initialization scripts included in the rebuilt image.

## Troubleshooting

Check the service status:

```bash
docker compose ps postgres-operational
```

Inspect PostgreSQL logs:

```bash
docker compose logs postgres-operational
```

If an initialization script fails, inspect the logs, fix the SQL error,
rebuild the image and recreate the database with an empty volume.

If changes to the SQL scripts are not reflected in the database, check
whether the image has been rebuilt and whether the data volume was
already initialized.

If the host port is already in use, change `POSTGRES_PORT` in `.env`
and recreate the service:

```bash
docker compose up -d --force-recreate --wait postgres-operational
```