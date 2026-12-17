from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI

from api.config import get_settings
from api.error_handlers import register_error_handlers
from api.routers import auth, crops, farms, harvests, health, reference, sensors
from api.routers.security import get_current_user_id
from api.schemas.errors import error_responses


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban green API", lifespan=lifespan)
register_error_handlers(app)

v1 = APIRouter(prefix="/v1")
v1.include_router(auth.router)

protected = APIRouter(
    dependencies=[Depends(get_current_user_id)],
    responses=error_responses(401),
)
protected.include_router(reference.router)
protected.include_router(crops.router)
protected.include_router(farms.router)
protected.include_router(sensors.router)
protected.include_router(harvests.router)
v1.include_router(protected)


app.include_router(v1)
app.include_router(health.router)
