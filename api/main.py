from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI

from api.config import get_settings
from api.error_handlers import register_error_handlers
from api.routers import auth, crops, farms, harvests, health, reference, sensors
from api.routers.access import require
from api.routers.auth import get_current_user
from api.schemas.errors import error_responses
from api.services.access import Resource


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban green API", lifespan=lifespan)
register_error_handlers(app)

# Login can't require a token, since it is where the token comes from.
public_v1 = APIRouter(prefix="/v1")
public_v1.include_router(auth.router)

# Every route below needs a valid token and a role that allows it.
v1 = APIRouter(
    prefix="/v1",
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401, 403),
)


def _include(router: APIRouter, resource: Resource) -> None:
    v1.include_router(router, dependencies=[Depends(require(resource))])


_include(reference.router, Resource.REFERENCE)
_include(crops.router, Resource.CROPS)
_include(farms.router, Resource.FARMS)
_include(sensors.router, Resource.SENSORS)
_include(harvests.router, Resource.HARVESTS)


app.include_router(public_v1)
app.include_router(v1)
app.include_router(health.router)
