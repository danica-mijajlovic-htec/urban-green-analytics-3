"""Entry point of the Urban Green API."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.config import get_settings
from api.routers import health


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban Green API", lifespan=lifespan)

app.include_router(health.router)
