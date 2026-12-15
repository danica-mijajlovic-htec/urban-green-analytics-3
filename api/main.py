from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from api.config import get_settings
from api.errors import register_error_handlers
from api.routers import crops, farms, health, reference, sensors
from api.schemas.common import ErrorResponse


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(
    title="Urban green API",
    lifespan=lifespan,
    responses={422: {"model": ErrorResponse}},
)


register_error_handlers(app)
API_V1_PREFIX = "/v1"
v1 = APIRouter(prefix=API_V1_PREFIX)


v1.include_router(reference.router)
v1.include_router(crops.router)
v1.include_router(farms.router)
v1.include_router(sensors.router)
app.include_router(health.router)
app.include_router(v1)
