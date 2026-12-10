# Postgres

The operational database of the platform. The API reads and writes it,
and the pipelines extract from it.

It builds a custom image from `postgres:17`. The Dockerfile copies the numbered SQL scripts from `db/init/` into the image. On the first start, with an empty data volume, Postgres runs them in alphabetical order:

- `01_...` to `04_...` create the schema from the data model in `docs/`.
- `05_...` to `10_...` load the seed data from `data/` into it (see [Seed data](#seed-data)).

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

## Seed data

On the first start, the scripts `05` to `10` load the export files in `data/`
into the schema. Nothing is done by hand, and no generated copy of the data is
committed: the scripts read the files directly. `data/` is mounted read-only
into the container as `/data`.

### What is loaded

| Source file | Tables |
| --- | --- |
| `reference_values.csv` | `roles`, `quality_grades`, `sensor_types`, `infrastructure_types`, `growing_system_types`, `crop_categories` |
| `farms_export.csv` | `cities` (one row per distinct city, region and country), `farms` |
| `crops_export.csv` | `crops` |
| `sensors_export.csv` | `sensors` |
| `harvests_export.csv` | `harvests` |

Not loaded:

- `users_export.csv`: passwords have to be hashed with the API's own code, so
  the API loads users and their permissions in a later ticket.
- `economics/`: prices and tariffs don't belong in the operational database.

### How

The load runs in two stages: the files go as they are into staging tables, and
SQL transforms them into the schema.

| Script | What it does |
| --- | --- |
| `05_staging_create_and_copy.sql` | Creates the `staging` schema with one table per file, every column `text`, and loads each file with `COPY … (FORMAT csv, HEADER MATCH)`. `HEADER MATCH` fails if a file's columns don't match its staging table. Then computes the migration time (see [Timestamps](#timestamps)). |
| `06_load_lookups_and_cities.sql` | Fills the lookup tables from `reference_values` and `cities` from the distinct farm locations. |
| `07_load_farms_and_crops.sql` | Fills `farms` and `crops`, resolving names to keys with joins. |
| `08_load_sensors_and_harvests.sql` | Fills `sensors` and `harvests` and converts the harvest timestamps. |
| `09_check_seed_load.sql` | Checks the loaded data against its source and against the promises below, and fails the start if anything is off. |
| `10_drop_staging.sql` | Drops the `staging` schema. |

Every table is filled by one set-based `INSERT … SELECT`, in the order of the
foreign keys: lookups and cities first, then farms and crops, then sensors and
harvests.

The lookup tables come from `reference_values.csv`, not from `SELECT DISTINCT`
over the data, because only that file has the descriptions, units and normal
ranges. A value in the data that is missing from the reference list makes its
join fail, and `09_check_seed_load.sql` catches it.

### Timestamps

| Column | Value |
| --- | --- |
| `harvests.harvested_at` | `harvested_at` from the export, as epoch seconds |
| `harvests.created_at` | `logged_at` from the export, as epoch seconds |
| every other `created_at`, and every `updated_at` | the migration time: the first midnight (UTC) after the latest `logged_at` in the export |

The harvest log is the only export with timestamps of its own. Every other row
from the old systems, and every `updated_at`, gets the same migration time.
`05_staging_create_and_copy.sql` computes it from the data, so it is later
than every `logged_at` even when the export is regenerated, and no `updated_at`
is before its `created_at`. For the current export it is `1788998400`, i.e.
`2026-09-10T00:00:00Z`. The same export always gives the same value, so every
fresh clone gets the same data. Every loaded row has `is_deleted = false`.

### Checks

An inner join drops a row that doesn't find its match, without an error. This is
the most common bug in this kind of load, so `09_check_seed_load.sql`:

- compares the row count of every loaded table with its source in `staging`,
- checks that the time between `harvested_at` and `created_at` adds up to the
  same total as in the export,
- checks that no `updated_at` is before its `created_at` and that no loaded row
  is marked deleted, so the promises in [Timestamps](#timestamps) are tested on
  every start.

Any mismatch raises an error and stops the scripts. The result is in the logs:

```bash
docker compose logs postgres-operational-db | grep 'seed load'
```

## Recreate from scratch

The scripts only run when the volume is empty. They are copied into the image,
so after changing a script, rebuild it:

```bash
docker compose down -v
docker compose up -d --build
```

**Warning:** `-v` deletes the volume and all data in it.

## If the first start fails

If a script fails, the first start stops, and `restart: unless-stopped` starts
the container again. The scripts don't run a second time, so the database
would come up with whatever was loaded before the error.

The health check catches this. It passes only when Postgres accepts TCP
connections **and** the `staging` schema is gone:

- During the first start, Postgres only listens on a local socket, so the
  check doesn't pass halfway through the scripts.
- `10_drop_staging.sql` drops `staging` only after every check in
  `09_check_seed_load.sql` has passed, so a failed load leaves it behind and
  the container stays `unhealthy`.

The check gives the first start up to 120 seconds (`start_period`) before
failures count, so a slow load isn't reported `unhealthy` while it is still
running. A successful check ends that period early, so a normal start is
`healthy` within seconds.

If the container is `unhealthy`, check why, fix it and recreate from scratch:

```bash
docker compose logs postgres-operational-db | grep -E 'ERROR|seed load'
```

Never edit the export files to make the load pass. If the data looks wrong, ask.
