from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.config import get_settings
from api.routers import health


@asynccontextmanager
async def lifespan(app: FastAPI):
    # fail at startup if  settings are missing, not on the first request
    get_settings()
    yield


app = FastAPI(title="Urban Green API", lifespan=lifespan)

app.include_router(health.router)
