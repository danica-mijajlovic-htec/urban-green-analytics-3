FROM python:3.13-slim

# Copy uv from its official image, matching the local version
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /bin/uv

WORKDIR /app

# Dependencies first,  this layer is cached until pyproject.toml or uv.lock change
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY api ./api

ENV PATH="/app/.venv/bin:$PATH"

# the API needs no special rights, so a flaw in it doesn't give an attacker root
RUN useradd --system --no-create-home app
USER app

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
