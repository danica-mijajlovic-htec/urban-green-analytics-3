from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from api.config import get_settings
from api.errors import register_error_handlers
from api.routers import crop, farm, harvest, health, reference, sensor


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban green API", lifespan=lifespan)
register_error_handlers(app)

v1 = APIRouter(prefix="/v1")

v1.include_router(reference.router)
v1.include_router(crop.router)
v1.include_router(farm.router)
v1.include_router(sensor.router)
v1.include_router(harvest.router)

app.include_router(health.router)
app.include_router(v1)
