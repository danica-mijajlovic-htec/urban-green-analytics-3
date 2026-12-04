# Urban Green Analytics Platform

The in-house data platform of Urban Green, a fictional indoor farming company
with 75 farms across seven German cities. It takes sensor telemetry, harvest logs and farm
metadata and turns them into dashboards for the people running the farms, a daily written
summary, and answers to questions asked in plain language.

The platform is built during the Fusion Internship, one service at a time, and every
service runs locally in Docker.

## Running the platform

```
docker compose up -d
```

This starts every service defined in `docker-compose.yaml`. The file starts out empty, and
each module adds its services to it.

## Development setup

After cloning, set up the Python environment and install the pre-commit hook:

```
uv sync
uv run pre-commit install
```

`uv sync` creates `.venv` with the project's Python version and the development
tools pinned in `uv.lock`, including Ruff and pre-commit. `uv run pre-commit install`
registers a Git hook in your clone, so Ruff lints and formats your changes before
every commit. The hook lives only in your local `.git` folder, so every clone needs
this step once.

To run the same checks on the whole repository by hand:

```
uv run pre-commit run --all-files
```

Ruff's settings are in `pyproject.toml`. The hook runs Ruff through uv, so it always
uses the version locked in `uv.lock`, the same one CI uses.

## Repository layout

```
docker-compose.yaml   every service, grows from Module 1
pyproject.toml        one Python project for the whole platform
.github/              CI workflows, code owners and the contribution guide
docs/                 how to run each part, and notes on decisions
data/                 the seed data
api/                  Module 1: the FastAPI app, its tests and the user seed step
  bruno/              the API collections
etl/
  dags/               Module 2 onward: Airflow DAGs
  ingestion/          Module 2: the Spark streaming job
  transformations/    Module 3: the Spark transformation jobs
ai/
  mcp/                Module 5: the ClickHouse MCP server
  automations/        Module 5: the LangChain automations, including the daily report
services/             one folder per running service, with its configuration
```

The layout is fixed from the start and stays the same for the whole project. Each folder
fills up when its module arrives.

## Contributing

Read [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md) before your first pull request.
