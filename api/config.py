from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """What every part of the API that talks to the database needs."""

    model_config = SettingsConfigDict(env_prefix="API_")
    database_url: str


class SeedSettings(DatabaseSettings):
    """The seed step's settings. It signs no tokens, so it gets no
    signing secret."""

    # Relative to the repository root, and to /app in the container.
    users_csv: str = "data/users_export.csv"


class Settings(DatabaseSettings):
    """The API server's settings."""

    # SecretStr hides the value in logs and error messages.
    jwt_secret: SecretStr = Field(min_length=32)
    # A token can't be revoked once issued, so it lives only briefly.
    jwt_expire_minutes: int = Field(default=15, gt=0, le=60)


@lru_cache  # read settings only once
def get_settings():
    return Settings()
