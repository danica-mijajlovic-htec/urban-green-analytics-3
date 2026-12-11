"""Engine and session setup for SQLAlchemy."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from api.settings import Settings


def create_db_engine(settings: Settings) -> Engine:
    """Build the engine. It does not connect until first use."""
    return create_engine(
        settings.database_url.get_secret_value(),
        # Test each pooled connection before handing it out, so a
        # restart of Postgres does not leave the API with dead ones.
        pool_pre_ping=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Build the factory that creates one session per request."""
    return sessionmaker(bind=engine, expire_on_commit=False)
