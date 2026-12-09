# Urban Green Analytics Platform

The in-house data platform of Urban Green, a fictional indoor farming company
with 75 farms across seven German cities. It takes sensor telemetry, harvest
logs and farm metadata and turns them into dashboards for the people running
the farms, a daily written summary, and answers to questions asked in plain
language.

The platform is built during the Fusion Internship, one service at a time,
and every service runs locally in Docker.

## Prerequisites

- Docker Engine with Docker Compose.
- Python and uv for Python development.

## Configuration

Copy `.env.example` to `.env` in the repository root if it does not already
exist:

```bash
cp .env.example .env
```

Configure the environment variables required by the services you intend to run.

The `.env` file contains local configuration and credentials and must never
be committed to the repository.

## Running the platform

From the repository root, run:

```bash
docker compose up -d --build
```

This builds locally defined images and starts every service defined in
`docker-compose.yaml`. Each module adds its services to the platform.

Check the service status:

```bash
docker compose ps
```

Stop the platform:

```bash
docker compose down
```

Persistent data stored in named volumes is preserved when the platform
is stopped.

## Services

| Service | Compose service name | Documentation |
| --- | --- | --- |
| PostgreSQL operational database | `postgres-operational-db` | [PostgreSQL README](services/postgres/README.md) |

## Repository layout

```text
docker-compose.yaml   Docker Compose service definitions
.env.example          Environment variable template
pyproject.toml        One Python project for the whole platform
.github/              CI workflows, code owners and the contribution guide
docs/                 Project documentation and design decisions
data/                 Seed data
api/                  Module 1: FastAPI app, tests and user seed step
  bruno/              API collections
etl/
  dags/               Module 2 onward: Airflow DAGs
  ingestion/          Module 2: Spark streaming job
  transformations/    Module 3: Spark transformation jobs
ai/
  mcp/                Module 5: ClickHouse MCP server
  automations/        Module 5: LangChain automations, including the daily report
services/             One folder per running service
  postgres/           PostgreSQL operational database
    Dockerfile        Custom PostgreSQL image definition
    sqlscripts/       Database initialization scripts
    README.md         PostgreSQL setup and usage documentation
```

The layout is fixed from the start and stays the same for the whole project.
Each folder fills up when its module arrives.

## Data model

The operational database schema follows the
[operational data model](docs/data-model.md).

The database model is defined in
[docs/data-model.dbml](docs/data-model.dbml).

## Contributing

Read [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md) before your first
pull request.

### Pre-commit setup

After cloning the repository, install the development dependencies and
enable the pre-commit hook:

```bash
uv sync --locked
uv run --locked pre-commit install
```

Run the pre-commit checks manually:

```bash
uv run --locked pre-commit run --all-files
```