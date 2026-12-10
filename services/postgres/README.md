# Postgres

The operational database of the platform. The API reads and writes it,
and the pipelines extract from it.

It builds a custom image from `postgres:17`. The Dockerfile copies the
numbered SQL scripts from `db/init/` (`01_...` to `05_...`) into the image.
On the first start, with an empty data volume, Postgres runs them in
alphabetical order. They create the schema from the data model in `docs/`
and populate it with seed data from the original CSV files in `data/`.

## Start

1. Create your `.env` and set your own password:

   ```bash
   cp .env.example .env
   ```

2. Start Postgres from the repository root and wait for `healthy`:

   ```bash
   docker compose up -d --build --wait
   docker compose ps
   ```

Data is kept in the named volume `postgres-operational-db_data`, so it
survives `docker compose down` and `docker compose up -d`.

### Healthcheck

The healthcheck connects to PostgreSQL over TCP and verifies that the
`harvests` table contains data. The check fails if the connection
cannot be established, the query fails, or the table is empty.

Since the seed load runs within a single transaction, a failed load
cannot leave partially committed seed data.

A 60-second start period allows additional time for schema creation
and seed loading before failed health checks count toward the retry
limit. The container can become healthy earlier if the check succeeds.

## Seed data

The `05_seed_data.sql` script automatically loads the operational seed
data on the first start. The repository's `data/` directory is mounted
at `/data` inside the container as read-only, so the original CSV files
are read directly without being modified.

### Data sources

| Source file | Target tables |
| --- | --- |
| `reference_values.csv` | `roles`, `quality_grades`, `sensor_types`, `infrastructure_types`, `growing_system_types`, `crop_categories` |
| `farms_export.csv` | `cities`, `farms` |
| `crops_export.csv` | `crops` |
| `sensors_export.csv` | `sensors` |
| `harvests_export.csv` | `harvests` |

The `users_export.csv` file is intentionally excluded. Users and their
permissions are loaded separately by the API, which is responsible for
password hashing.

The economic datasets in `data/economics/` are outside the scope of
operational seed data initialization.

### Loading process

The seed script runs within a single transaction:

1. Create temporary staging tables with text columns matching the
   original CSV files.
2. Load the CSV files using `COPY` with `HEADER MATCH` to validate
   column names and their order against the staging table definitions.
3. Populate reference tables and extract distinct cities.
4. Transform and insert operational data using set-based
   `INSERT ... SELECT` statements in foreign key dependency order.
5. Validate reference types and compare the row count of every
   populated table against its source.
6. Commit the transaction and automatically remove the staging tables
   using `ON COMMIT DROP`.

Foreign keys are resolved by matching source names against the
corresponding tables. `LEFT JOIN` is used together with `NOT NULL`
constraints to prevent unmatched source rows from being silently
discarded.

Each `INSERT ... SELECT` uses an explicit `ORDER BY` to ensure
deterministic ID generation across fresh initializations using the
same source data and database configuration. Business keys are used
where available, with additional sorting criteria for harvest records.

Generated IDs are reproducible for unchanged source data but are not
guaranteed to remain the same when source records change.

If any transformation or validation fails, the seed transaction is
rolled back. No partially loaded seed data is committed.

The script is intended for initialization of an empty database, not
for repeated execution against an existing populated database.

### Audit fields and timestamps

All timestamps are stored as Unix epoch seconds (`BIGINT`).

- For tables without source timestamps, `created_at` and `updated_at`
  are set to the start time of the seed transaction using
  `transaction_timestamp()`.
- For `harvests`, `harvested_at` is converted from the original
  `harvested_at` value, while `created_at` and `updated_at` are both
  converted from the original `logged_at` value.
- All loaded rows have `is_deleted` set to `false` through the
  schema's default value.

The source harvest timestamps are parsed as `timestamptz` to account
for their UTC time zone. The original harvest and logging timestamps
are preserved at second-level precision, including the time between
them.

Audit timestamps generated at import time may differ between fresh
database initializations.

### Validation

The seed script validates row counts before committing the transaction
and reports the number of successfully loaded rows for each table.

With the current CSV exports, the expected row counts immediately
after initialization are:

| Table | Rows |
| --- | ---: |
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
| `harvests` | 50381 |
| `users` | 0 |
| `user_permissions` | 0 |
| **Total** | **51031** |

These counts are provided for reference. The seed script calculates
the expected counts dynamically from the source data for each
populated table.

To inspect the initialization and validation results:

```bash
docker compose logs postgres-operational-db
```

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
docker compose exec postgres-operational-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

With DBeaver, create a PostgreSQL connection with the values above.

## Recreate from scratch

The initialization scripts only run when the data volume is empty.
For local development, after changing an initialization script or
receiving updated seed CSV files, recreate the database:

```bash
docker compose down -v
docker compose up -d --build --wait
```

**Warning:** `-v` deletes the Compose-managed volumes and all data in
them. Only use this command when the existing data can be safely
discarded.

If an initialization script fails, inspect the logs:

```bash
docker compose logs postgres-operational-db
```

A failed initialization may leave an initialized data directory behind.
Restarting the container does not rerun the initialization scripts
against an existing data directory.

Fix the underlying issue and recreate the database from scratch.