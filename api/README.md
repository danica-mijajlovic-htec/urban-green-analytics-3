# API

The HTTP API of the platform. Admins set up farms and sensors, operators record
harvests, and managers look at their farms through it. It is built with
FastAPI, talks to Postgres through SQLAlchemy and is tested with pytest.

The API is part of the repository's one Python project: its dependencies are in
the root `pyproject.toml` and `uv.lock`.

## Structure

The code is split into layers, so that the logic can be tested on its own,
without a database.

```
api/
├── main.py          # the FastAPI app; includes the routers
├── config.py        # settings, read from API_* environment variables
├── routers/         # HTTP: paths, status codes, request and response
├── services/        # business logic; knows neither HTTP nor SQL
├── repositories/    # data access: the only code that talks to SQLAlchemy
├── models/          # SQLAlchemy classes that map the existing tables
├── schemas/         # Pydantic models: the JSON that goes in and out
├── tests/           # unit tests, without a database
└── Dockerfile       # the API image, built with uv and the lockfile
```

A request goes down through the layers and back up. For `GET /health`:

1. `routers/health.py` receives the request and asks the service.
2. `services/health.py` asks the repository whether the database answers and
   decides between `up` and `down`.
3. `repositories/health.py` runs `SELECT 1` through the session from
   `repositories/session.py`.
4. The router returns `200` for `up` and `503` for `down`.

Each layer gets the one below it through FastAPI's dependencies (`Depends`).
In a test, `app.dependency_overrides` replaces the repository with a fake, so
the router and the service run for real and nothing below the repository does.

The schema belongs to the init scripts in `services/postgres/`. The models only
map tables that already exist, and the API never creates or alters tables.

## Settings

Every variable the API reads starts with `API_` and is documented in
`.env.example`.

| Variable | Purpose |
| --- | --- |
| `API_DATABASE_URL` | SQLAlchemy URL of the operational database, e.g. `postgresql+psycopg://user:password@host:5432/db` |

If `API_DATABASE_URL` is missing, the API still starts, but every request that needs the database fails with a 500 and a validation error in the logs.

## Run with Docker Compose

Set `API_DATABASE_URL` in your `.env` (see `.env.example`). Inside Docker
Compose the database host is the Postgres service name,
`postgres-operational-db`. Then, from the repository root:

```bash
docker compose up -d --build
docker compose ps
```

The API starts only once Postgres is `healthy`, which also means the seed data
has loaded. It listens on port 8000:

- Interactive docs: <http://localhost:8000/docs>
- Health check: <http://localhost:8000/health>

The image installs exactly the dependencies in `uv.lock` (`uv sync --locked`),
without the dev dependencies, and runs as a non-root user. After changing the
code, rebuild it with `--build`.

## Run locally

For development with auto-reload, run the API outside Docker. Stop the API
container first (`docker compose stop fastapi-operational-api`), so that port 8000 is free. Outside
Docker the database host is `localhost`:

```bash
docker compose up -d postgres-operational-db
API_DATABASE_URL='postgresql+psycopg://<user>:<password>@localhost:5432/<db>' \
  uv run fastapi dev api/main.py
```

Use single quotes around the URL, so that the shell doesn't interpret special
characters in the password, such as `!`.

## Tests and coverage

```bash
uv run pytest
```

This runs the unit tests and measures coverage in one go. The settings are in
`pyproject.toml`, so a local run and CI apply the same rules:

- the run fails if a test fails or coverage is below 90%,
- the report in the terminal lists the lines no test ran (`Missing`).

The tests don't need a running database or any `API_` variable. CI runs the
same command in the `test` check on every pull request.

For a browsable report, open `htmlcov/index.html` after:

```bash
uv run pytest --cov-report=html
```

### Why data access is left out of coverage

`api/repositories/` is left out of the coverage figure. Its code only sends
queries to the database, and a unit test can't show that a query is right:
with a fake session it could only check that a method was called. The tests
replace the repositories with fakes instead, so their lines never run.

This hides nothing that matters, because the repositories hold no business
logic: every decision is in the services, and those are measured. Queries are
checked by hand against the seeded database.
