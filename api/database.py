"""Engine and session setup for SQLAlchemy."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from api.settings import Settings

# Without a limit, an unreachable host can hold a connection attempt
# for minutes and /health would hang instead of answering 503.
CONNECT_TIMEOUT_SECONDS = 3


def create_db_engine(settings: Settings) -> Engine:
    """Build the engine. It does not connect until first use."""
    url = make_url(settings.database_url.get_secret_value())
    connect_args: dict[str, int] = {}
    if url.get_backend_name() == "postgresql":
        connect_args["connect_timeout"] = CONNECT_TIMEOUT_SECONDS
    return create_engine(
        url,
        connect_args=connect_args,
        # Test each pooled connection before handing it out, so a
        # restart of Postgres does not leave the API with dead ones.
        pool_pre_ping=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Build the factory that creates one session per request."""
    return sessionmaker(bind=engine, expire_on_commit=False)
