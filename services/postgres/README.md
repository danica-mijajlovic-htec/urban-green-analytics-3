# PostgreSQL

PostgreSQL is the operational database of the Urban Green Analytics Platform.
It stores farm metadata, sensors, crops, harvest logs, API users and farm
assignments.

The service uses the official PostgreSQL 17 Docker image.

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
docker compose up -d postgres
docker compose ps postgres
```

The database is ready to accept connections when the service reports
`healthy`.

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

Other services on the Docker Compose network connect using the hostname
`postgres` and port `5432`.

### psql

The PostgreSQL command-line client is available inside the container:

```bash
docker compose exec postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Useful psql commands:

- `\dt` — list tables.
- `\d farms` — describe the farms table.
- `\di` — list indexes.
- `\q` — exit psql.

## Schema initialization

The schema follows the operational data model documented in
[`docs/data-model.md`](../../docs/data-model.md).

SQL scripts are mounted into `/docker-entrypoint-initdb.d` and executed
in alphabetical order when the PostgreSQL data directory is initialized
for the first time.

| Script | Purpose |
| --- | --- |
| `001_reference_tables.sql` | Creates six lookup tables and the cities table |
| `002_operational_tables.sql` | Creates six operational tables and their relationships |
| `003_indexes.sql` | Creates indexes for foreign keys and expected query patterns |

The schema contains 13 tables. Each table has a generated bigint primary
key, non-null epoch-second timestamps and an `is_deleted` flag that
defaults to false.

Unique constraints include soft-deleted rows. Deleted entities are
restored rather than recreated with the same unique values.

The initialization scripts create empty tables. Loading source data is
handled separately.

## Indexing strategy

Primary keys and unique constraints automatically create indexes.

Additional indexes support:

- Foreign key lookups and joins.
- Farm-scoped sensor and harvest queries.
- Harvest filtering by farm and time range.
- User-to-farm and farm-to-user lookups.
- Incremental extraction based on `updated_at`.

Composite indexes are reused where their leading columns cover existing
lookup requirements, avoiding redundant indexes.

Indexes on `updated_at` include soft-deleted records so that downstream
pipelines can detect deletions.

The purpose of each additional index is documented in `003_indexes.sql`.

## Data persistence

Database files are stored in the `postgres_data` named volume.

Removing and recreating the container does not remove the stored data:

```bash
docker compose down
docker compose up -d
```

Initialization scripts are not executed again when the database has
already been initialized.

## Recreating the database

To recreate the local database from scratch, run:

```bash
docker compose down -v
docker compose up -d --wait
```

**Warning:** `docker compose down -v` permanently removes the project's
Compose-managed volumes and their data. Only use it when the existing
data can safely be discarded.

On the next startup, PostgreSQL initializes an empty database and
executes all initialization scripts again.

## Troubleshooting

Check the service status:

```bash
docker compose ps postgres
```

Inspect PostgreSQL logs:

```bash
docker compose logs postgres
```

If an initialization script fails, inspect the logs, fix the SQL error
and recreate the database with an empty volume.

If the host port is already in use, change `POSTGRES_PORT` in `.env`
and recreate the service.