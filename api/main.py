from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.config import get_settings
from api.errors import register_error_handlers
from api.routers import crop, farm, health, reference, sensor


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban green API", lifespan=lifespan)
app.include_router(health.router)

app = FastAPI(title="Urban green API", lifespan=lifespan)
register_error_handlers(app)
app.include_router(health.router)

app.include_router(health.router)
app.include_router(reference.router)
app.include_router(crop.router)
app.include_router(farm.router)
app.include_router(sensor.router)
