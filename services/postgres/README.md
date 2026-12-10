# Postgres

The operational database of the platform. The API reads and writes it,
and the pipelines extract from it.

It builds a custom image from `postgres:17`. The Dockerfile copies the numbered SQL scripts from `db/init/` into the image. On the first start, with an empty data volume, Postgres runs them in alphabetical order. Scripts `01_...` to `04_...` create the schema from the data model in `docs/`, and scripts `05_...` to `09_...` load the export files from `data/` into it (see [Initial data load](#initial-data-load)).

## Start

1. Create your `.env` and set your own password:

   ```bash
   cp .env.example .env
   ```

2. Start Postgres from the repository root and wait for `healthy`:

   ```bash
   docker compose up -d
   docker compose ps
   ```

Data is kept in the named volume `postgres-operational-db_data`, so it survives
`docker compose down` and `docker compose up -d`.

## Connect

| Setting | Value |
| --- | --- |
| Host | `localhost` |
| Port | `POSTGRES_PORT` from `.env` (default: 5432) |
| User | `POSTGRES_USER` from `.env` |
| Password | `POSTGRES_PASSWORD` from `.env` |
| Database | `POSTGRES_DB` from `.env` |

With psql:

```bash
docker compose exec postgres-operational-db psql -U <POSTGRES_USER> -d <POSTGRES_DB>
```

With DBeaver, create a PostgreSQL connection with the values above.

## Recreate from scratch

The scripts only run when the volume is empty. After changing a script:

```bash
docker compose down -v
docker compose up -d --build
```

**Warning:** `-v` deletes the volume and all data in it.

To reset only Postgres and keep the volumes of the other services:

```bash
docker compose rm -sf postgres-operational-db
docker volume rm urban-green_postgres-operational-db_data
docker compose up -d --build postgres-operational-db
```

If a script fails, the container stops. Check why with
`docker compose logs postgres-operational-db`.

## Initial data load

On the first start of an empty database, the init scripts load the export files from `data/` into the schema. No manual steps are needed.

### What gets loaded

| File | Tables |
|---|---|
| `reference_values.csv` | `roles`, `quality_grades`, `sensor_types`, `infrastructure_types`, `growing_system_types`, `crop_categories` |
| `farms_export.csv` | `cities`, `farms` |
| `crops_export.csv` | `crops` |
| `sensors_export.csv` | `sensors` |
| `harvests_export.csv` | `harvests` |

Not loaded:

- `users_export.csv`: passwords have to be hashed with the same code the API uses to check them, so users are loaded by the API in a later ticket.
- `data/economics/`: prices and tariffs do not go into Postgres.

### How it works

`data/` is mounted read-only into the container at `/data`. The Postgres image runs every script in `/docker-entrypoint-initdb.d/` in alphabetical order, but only when the database is empty.

| Script | What it does |
|---|---|
| `01`–`04` | Create the schema: tables, constraints and indexes. |
| `05_create_staging_tables.sql` | Creates one staging table per export file. Columns match the file exactly and are all `text`, so every file loads as it is. |
| `06_load_staging_tables.sql` | Loads each file into its staging table with `COPY … WITH (FORMAT csv, HEADER true)`. |
| `07_transform_tables.sql` | Fills the schema with one `INSERT … SELECT` per table, in foreign key order: lookup tables and cities, then farms and crops, then sensors and harvests. Names are resolved to keys with joins, and values are converted to their column types. |
| `08_check_row_counts.sql` | Compares the row count of every loaded table with its staging table. If a row failed to join, the script raises an error and the database does not start. |
| `09_drop_staging_tables.sql` | Drops the staging tables. |

Transformations:

- **Names to keys:** farm, city, crop, category, sensor type, infrastructure type, growing system and quality grade names are joined to their tables to get the foreign key.
- **Cities:** taken from `SELECT DISTINCT city, region, country` over the farms export.
- **Lookup tables:** each one is filled from the rows of `reference_values.csv` with its `reference_type`.
- **Types:** coordinates, weights and sensor ranges are cast to `numeric`, floor area and growing beds to `integer`.
- **Timestamps:** ISO 8601 strings such as `2020-01-01T05:00:00Z` are converted to epoch seconds with `extract(epoch FROM value::timestamptz)::bigint`.

### Where `created_at` and `updated_at` come from

| Table | `created_at` | `updated_at` |
|---|---|---|
| `harvests` | `logged_at` from the export, the moment the harvest was entered in the old system | same as `created_at`, the row has not changed since |
| every other table | time of the load | time of the load |

Only the harvests export has timestamps of its own. For every other row the old systems give no creation time, so the time of the load is used: it is when the row was created in this database.

`harvested_at` is kept as its own column, so the time between the harvest and its entry is preserved.

Every loaded row has `is_deleted = false`.

### Expected row counts

| Table | Rows |
|---|---|
| `roles` | 3 |
| `quality_grades` | 5 |
| `sensor_types` | 7 |
| `infrastructure_types` | 2 |
| `growing_system_types` | 3 |
| `crop_categories` | 4 |
| `cities` | 7 |
| `farms` | 75 |
| `crops` | 19 |
| `sensors` | 525 |
| `harvests` | 50 381 |
