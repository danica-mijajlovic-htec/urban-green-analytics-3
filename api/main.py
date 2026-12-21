from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI

from api.config import get_settings
from api.error_handlers import register_error_handlers
from api.routers import (
    auth,
    crops,
    farms,
    harvests,
    health,
    reference,
    sensors,
    users,
)
from api.routers.authorization import get_request_scope
from api.schemas.errors import error_responses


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

# Every route below requires authentication and authorization.
v1 = APIRouter(
    prefix="/v1",
    dependencies=[Depends(get_request_scope)],
    responses=error_responses(401, 403),
)

v1.include_router(reference.router)
v1.include_router(crops.router)
v1.include_router(farms.router)
v1.include_router(sensors.router)
v1.include_router(harvests.router)
v1.include_router(users.router)

app.include_router(public_v1)
app.include_router(v1)
app.include_router(health.router)
