# Postgres

The operational database of the platform. The API reads and writes it,
and the pipelines extract from it.

It builds a custom image from `postgres:17`. The Dockerfile copies the numbered SQL scripts from `db/init/` (`01_...` to `04_...`) into the image. On the first start, with an empty data volume, Postgres runs them in alphabetical order. They create the schema from the data model in `docs/`. The tables are empty, because loading the data is a separate ticket.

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

If a script fails, the container stops. Check why with
`docker compose logs postgres-operational-db`.
