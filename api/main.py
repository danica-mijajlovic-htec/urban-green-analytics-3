"""Creates the FastAPI application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.database import create_db_engine, create_session_factory
from api.routers import health
from api.settings import Settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create the engine when the API starts, dispose it on stop."""
    settings = Settings()
    engine = create_db_engine(settings)
    app.state.session_factory = create_session_factory(engine)
    yield
    engine.dispose()


def create_app() -> FastAPI:
    """Build a new application.

    A function instead of a single global object, so every test can
    get its own app and nothing leaks from one test to the next.
    """
    app = FastAPI(title="Urban Green API", lifespan=lifespan)
    app.include_router(health.router)
    return app


app = create_app()
