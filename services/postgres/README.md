# Postgres

The operational database of the platform. The API reads and writes it,
and the pipelines extract from it.

It builds a custom image from `postgres:17`. The Dockerfile copies the numbered SQL scripts from `db/init/` into the image and `docker-compose.yaml` mounts `data/` read-only at `/data`. On the first start, with an empty data volume, Postgres runs the scripts in alphabetical order:  `01` to `04` create the schema from the data model in `docs/` and `05` to `08` load the data.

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

## Loaded data

On the first start the scripts load these files from `data/`: `reference_values.csv`, `farms_export.csv`, `crops_export.csv`, `sensors_export.csv` and `harvests_export.csv`.

`users_export.csv` is not loaded. Passwords must be hashed with the same code the API uses to check them, so the API loads users in a later ticket.

How it works:

1. `05` creates staging tables with the same columns as the files, all as `text`.
2. `06` loads the files into them with `COPY`.
3. `07` fills the real tables with one `INSERT ... SELECT` per table, in foreign key order. Names become ids through joins and `reference_values` is split by `reference_type` into the six lookup tables. Cities are the distinct city, region and country values of the farms file. At the end it compares every table's row count with its source and stops the load if they differ, because a join that finds no match drops rows silently.
4. `08` drops the staging tables.

### Where `created_at` and `updated_at` come from

- **Harvests:** `harvested_at` and `logged_at` are ISO 8601 strings in UTC, converted to epoch seconds, so the time between them is kept. `created_at` is `logged_at` and `updated_at` has the same value, because the old system recorded no later change.
- **All other tables:** the files have no timestamps, so `created_at` and `updated_at` are the time of the load. Every row of one load has the same value.
- Every loaded row has `is_deleted = false`.

## Recreate from scratch

The scripts only run when the volume is empty. After changing a script:

```bash
docker compose down -v
docker compose up -d --build
```

**Warning:** `-v` deletes the volume and all data in it.

If a script fails, the container stops. Check why with
`docker compose logs postgres-operational-db`.
