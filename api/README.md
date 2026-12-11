# API

The FastAPI app of the platform. Admins, operators and managers work with the
operational data through it. For now it has one endpoint, `GET /health`, which
reports whether the API can reach the database.

## Structure

```
api/
├── main.py          creates the app, checks the settings on startup
├── config.py        settings, read from API_ environment variables
├── database.py      SQLAlchemy engine and one session per request
├── routers/         HTTP only: paths, status codes
├── services/        the logic
├── repositories/    data access: the only code that runs SQL
├── schemas/         request and response shapes
├── tests/           unit tests, they never need a database
└── Dockerfile
```

A request goes router, then service, then repository. In tests, FastAPI's
dependency overrides replace the repository with a fake, so no database is needed.

The tables are created by the scripts in `services/postgres/`. The API never
creates or changes tables.

## Settings

Every variable starts with `API_` and is documented in `.env.example`.

| Variable | Meaning |
| --- | --- |
| `API_DATABASE_URL` | SQLAlchemy URL of the database |
| `API_PORT` | Host port the API is published on (Docker Compose only) |

The API refuses to start without `API_DATABASE_URL`. The log names the missing
variable.

## Run the API

With Docker, from the repository root:

```bash
docker compose up -d --build
```

The API starts after Postgres is healthy. The interactive docs are at
[interactive docs](http://localhost:8000/docs), and the health check is at
[http://localhost:8000/health](http://localhost:8000/health).

`/health` returns 200 when the database answers, and 503 when it doesn't.

To run it on your machine instead, use `localhost` and `POSTGRES_PORT` in the URL:

```bash
API_DATABASE_URL="postgresql+psycopg://<user>:<password>@localhost:5432/<db>" \
uv run uvicorn api.main:app --reload
```

## Run the tests

```bash
uv run pytest
```

No database is needed. The run prints the coverage report and fails if coverage
is below 90%. The threshold is set once in `pyproject.toml`, so local runs and
CI use the same rule.

## Coverage

`repositories/`, `database.py` and `tests/` are left out of the coverage figure.
The first two only talk to SQLAlchemy  and a unit test can't show that a SQL
query is right. They contain no logic, because the logic is in `services/`,
which is covered. The queries are checked by hand against the seeded database.
