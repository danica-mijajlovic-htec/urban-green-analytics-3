from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.config import get_settings
from api.error_handlers import register_error_handlers
from api.routers import crops, farms, health, reference, sensors


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban green API", lifespan=lifespan)
register_error_handlers(app)
app.include_router(health.router)
app.include_router(crops.router)
app.include_router(farms.router)
app.include_router(sensors.router)
app.include_router(reference.router)
