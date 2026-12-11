# API

The FastAPI application of the Urban Green platform. Admins set up farms
and sensors, operators record harvests and managers look at their farms
through it. This folder holds the skeleton every endpoint is built on.

## Structure

```
api/
  main.py            creates the app and its database engine
  settings.py        configuration, read from API_ environment variables
  database.py        SQLAlchemy engine and session factory
  dependencies.py    what FastAPI builds for each request
  exceptions.py      errors shared between layers
  routers/           HTTP only: parse the request, call a service, answer
  services/          the logic, with no HTTP and no SQLAlchemy
  repositories/      data access, the only code that talks to SQLAlchemy
  schemas/           request and response bodies (Pydantic)
  tests/             unit tests
  bruno/             API collections
```

A request flows one way: router, service, repository. Each layer only
knows the one below it, and a service names what it needs from the layer
below as a `Protocol`. That is what lets a test replace the repository
with a fake and run everything above it without a database.

The schema belongs to the init scripts in `services/postgres/`. The
SQLAlchemy models map tables that already exist. The application never
creates or alters tables.

## Configuration

Every variable the API reads starts with `API_` and is documented in
`.env.example`. The API shares no variables with other services, even
when two hold the same value.

| Variable | Required | Meaning |
| --- | --- | --- |
| `API_DATABASE_URL` | yes | SQLAlchemy URL of the database |
| `API_PORT` | no | Host port for Docker, default 8000 |

## Running the API

With Docker, which starts the API once Postgres is healthy:

```
cp .env.example .env
docker compose up -d
```

The interactive docs are at http://localhost:8000/docs and the health
check is at http://localhost:8000/health. It returns 200 when the API
can reach the database and 503 when it cannot.

Without Docker, with Postgres already running, set `API_DATABASE_URL`
in `.env` to use `localhost` and the value of `POSTGRES_PORT`, then:

```
uv sync --locked
uv run uvicorn api.main:app --reload
```

## Tests

```
uv run pytest
```

Unit tests never need a running database. Coverage is measured on every
run, the missing lines are listed, and the run fails below 90%. The
threshold is set once, in `pyproject.toml`, so local runs and CI apply
the same rule. CI runs the same command in a job named `test`.

To see which lines are missing in detail:

```
uv run pytest --cov-report=html
```

and open `htmlcov/index.html`.

### Why the data-access layer is not in the coverage figure

`api/repositories/` is excluded from coverage. A unit test cannot say
whether a SQL query is right, because that depends on the real schema
and real data. Counting those lines would only show that they ran
against a mock, which proves nothing.

This is safe only while repositories stay thin. Business logic belongs
in services, which are covered. If a repository starts to decide
things, move that code up. Queries are checked by hand against the
seeded database.

### Writing tests

- Replace a repository with a fake through `app.dependency_overrides`.
  The `app` fixture builds a new app for every test and clears the
  overrides afterwards, so no test can leave state behind for another.
- Assert on behavior that would break if the code were wrong, not just
  that the code ran.