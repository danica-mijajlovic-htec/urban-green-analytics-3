# Postgres

The operational database of the platform. The API reads and writes it,
and the pipelines extract from it.

It builds a custom image from `postgres:17`. The Dockerfile copies the numbered SQL scripts from `db/init/` (`01_...` to `04_...`) into the image. On the first start, with an empty data volume, Postgres runs them in alphabetical order. They create the schema from the data model in `docs/`.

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

## Initial data

On the first start, with an empty data volume, three more scripts load the
exports from `data/` (mounted read-only at `/data`). `users_export.csv` is
left out on purpose: the API loads users in a later ticket, because it has to
hash their passwords.

1. `05_stages.sql` creates one staging table per file (`stg_*`, every column
   `text`) and loads the file into it with `COPY`.
2. `06_transform.sql` fills the real tables with one `INSERT ... SELECT` per
   table, in the order of the foreign keys: lookup tables and `cities`, then
   `crops` and `farms`, then `sensors` and `harvests`. Names are joined to ids
   and text is converted to the column types. After the inserts, a check
   compares the row count of every table with its staging table and raises an
   error on a mismatch, so a row lost in a join stops the load. The whole
   script is one transaction.
3. `07_cleanup.sql` drops the staging tables.

| Source file | Loaded into | Rows |
| --- | --- | --- |
| `reference_values.csv` | `crop_categories` | 4 |
| | `growing_system_types` | 3 |
| | `infrastructure_types` | 2 |
| | `quality_grades` | 5 |
| | `sensor_types` | 7 |
| | `roles` | 3 |
| `farms_export.csv` | `cities` (distinct city, region, country) | 7 |
| | `farms` | 75 |
| `crops_export.csv` | `crops` | 19 |
| `sensors_export.csv` | `sensors` | 525 |
| `harvests_export.csv` | `harvests` | 50381 |

### Timestamps

- `harvested_at` and `logged_at` in `harvests_export.csv` are ISO 8601 strings
  in UTC. Both are converted with `extract(epoch FROM value::timestamptz)::bigint`,
  so the time between them is preserved.
- `logged_at` becomes `created_at` of the harvest, because it is the moment the
  harvest was recorded in the old system. `updated_at` is set to the same
  value, because the old systems never changed a row after recording it.
- The other files have no timestamps. For those rows `created_at` and
  `updated_at` are the moment of the load (the same value for every row, as it
  is one transaction).
- `is_deleted` is `false` for every loaded row (the column default).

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

If a script fails, the container stops. Check why with
`docker compose logs postgres-operational-db`.


