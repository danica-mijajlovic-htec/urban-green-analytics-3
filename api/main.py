from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI

from api.config import get_settings
from api.error_handlers import register_error_handlers
from api.routers import auth, crops, farms, harvests, health, reference, sensors
from api.routers.auth import get_current_user
from api.routers.permissions import allow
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

# Every route below needs a valid token.
v1 = APIRouter(prefix="/v1", dependencies=[Depends(get_current_user)])

# Each router checks the caller's roles against the matrix in
# api/authorization.py before any of its routes run.
RESOURCES = [
    (reference.router, "reference"),
    (crops.router, "crops"),
    (farms.router, "farms"),
    (sensors.router, "sensors"),
    (harvests.router, "harvests"),
]
for router, resource in RESOURCES:
    v1.include_router(
        router,
        dependencies=[Depends(allow(resource))],
        responses=error_responses(403),
    )


app.include_router(public_v1)
app.include_router(v1)
app.include_router(health.router)
