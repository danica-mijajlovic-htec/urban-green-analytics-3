from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from starlette.middleware.authentication import AuthenticationMiddleware

from api.authentication import JWTAuthenticationBackend, get_current_user
from api.config import get_settings
from api.error_handlers import (
    authentication_error_handler,
    register_error_handlers,
)
from api.routers import auth, crops, farms, harvests, health, reference, sensors
from api.schemas.errors import ErrorResponse


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Fail at startup if the settings are missing or invalid."""
    get_settings()
    yield


app = FastAPI(title="Urban green API", lifespan=lifespan)

register_error_handlers(app)

app.add_middleware(
    AuthenticationMiddleware,
    backend=JWTAuthenticationBackend(),
    on_error=authentication_error_handler,
)

v1 = APIRouter(
    prefix="/v1",
    dependencies=[Depends(get_current_user)],
    responses={401: {"model": ErrorResponse}},
)

v1.include_router(reference.router)
v1.include_router(crops.router)
v1.include_router(farms.router)
v1.include_router(sensors.router)
v1.include_router(harvests.router)

app.include_router(v1)
app.include_router(auth.router, prefix="/v1")
app.include_router(health.router)
