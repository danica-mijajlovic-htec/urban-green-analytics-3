# Postgres

The operational database of the platform. The API reads and writes it, and the
pipelines extract from it. It runs the official `postgres:17` image.

## Start

1. Copy `.env.example` to `.env` if you have not done it yet and set the
   `POSTGRES_*` variables (every variable is described in `.env.example`).
2. Start the database from the repository root:

   ```bash
   docker compose up -d postgres
   ```

3. Wait until the service reports `healthy`:

   ```bash
   docker compose ps
   ```

Other services can wait for the database with
`depends_on: { postgres: { condition: service_healthy } }`.

Data lives in the named volume `postgres_data`, so it survives
`docker compose down` followed by `docker compose up -d`.

## Connect

With `psql` inside the container:

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

With DBeaver or any other client:

| Setting  | Value                              |
|----------|------------------------------------|
| Host     | `localhost`                        |
| Port     | `POSTGRES_PORT` from `.env` (5432) |
| Database | `POSTGRES_DB` from `.env`          |
| User     | `POSTGRES_USER` from `.env`        |
| Password | `POSTGRES_PASSWORD` from `.env`    |

Useful `psql` commands: `\dt` lists tables, `\d <table>` describes one table,
`\di` lists indexes, `\q` quits.

## Recreate from scratch

The scripts in this folder run only when the data volume is empty, so after
changing a script you have to recreate the database:

```bash
docker compose down -v
docker compose up -d postgres
```

**Warning:** `-v` deletes the volume and all data in it.

If a script fails, the container stops. The log shows which script and line:

```bash
docker compose logs postgres
```

## Schema

Postgres runs the `.sql` files in this folder in alphabetical order on the
first start, so they are numbered. Parent tables come before the tables that
reference them.

| Script                          | Content                                                         |
|---------------------------------|-----------------------------------------------------------------|
| `01_common.sql`                 | `epoch_now()`, the default for `created_at` and `updated_at`    |
| `02_lookup_tables.sql`          | `roles`, `quality_grades`, `sensor_types`, `infrastructure_types`, `growing_system_types`, `crop_categories` |
| `03_cities_farms.sql`           | `cities`, `farms`                                               |
| `04_crops_sensors_harvests.sql` | `crops`, `sensors`, `harvests`                                  |
| `05_users.sql`                  | `users`, `user_farms`                                           |
| `06_indexes.sql`                | Indexes for foreign keys and expected lookups, each with its reason |

The tables are created empty. The data model is in `docs/`.

### Conventions

- Every table has `id` (identity primary key), `created_at` and `updated_at`
  (epoch seconds, `bigint NOT NULL`, default `epoch_now()`) and
  `is_deleted` (`boolean NOT NULL DEFAULT false`).
- Rows are soft-deleted with `is_deleted = true`.
- Unique constraints are plain `UNIQUE` constraints and count soft-deleted rows
  too, so a name, email or serial number belongs to exactly one entity forever.
  A deleted row is restored by setting `is_deleted = false`, not recreated.
- `id` is `GENERATED ALWAYS`, so only the database assigns ids. The export has
  no id column, so the load never needs to supply one.
- There is no trigger: `updated_at` is not changed automatically on `UPDATE`.
  The code that writes the row must set it.
- The rule "admin has no `user_farms` rows, operator one, manager one per farm"
  is not enforced by the database. The API checks it.