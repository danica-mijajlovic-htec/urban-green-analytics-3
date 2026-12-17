from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI

from api.config import get_settings
from api.dependencies import get_current_user_id
from api.error_handlers import register_error_handlers
from api.routers import auth, crops, farms, harvests, health, reference, sensors
from api.schemas.errors import error_responses


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban green API", lifespan=lifespan)
register_error_handlers(app)

# Everything under /v1 needs a valid token. Login and /health are
# included further down, outside this router, so they stay open.
v1 = APIRouter(
    prefix="/v1",
    dependencies=[Depends(get_current_user_id)],
    responses=error_responses(401),
)

v1.include_router(reference.router)
v1.include_router(crops.router)
v1.include_router(farms.router)
v1.include_router(sensors.router)
v1.include_router(harvests.router)


app.include_router(v1)
app.include_router(auth.router, prefix="/v1")
app.include_router(health.router)
