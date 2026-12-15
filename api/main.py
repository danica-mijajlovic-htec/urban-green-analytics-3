from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.config import get_settings
from api.error_handlers import register_exception_handlers
from api.routers import health, v1


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban green API", lifespan=lifespan)

register_exception_handlers(app)

app.include_router(health.router)
app.include_router(v1.router)
