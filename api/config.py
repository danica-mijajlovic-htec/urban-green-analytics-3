from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_JWT_SECRET_LENGTH = 32
MAX_JWT_EXPIRE_MINUTES = 24 * 60


class DatabaseSettings(BaseSettings):
    """What every part of the API needs: the database."""

    model_config = SettingsConfigDict(
        env_prefix="API_",
        # Keep rejected values out of errors: they may be secrets.
        hide_input_in_errors=True,
    )
    database_url: str


class Settings(DatabaseSettings):
    """The running API. It also needs the token settings."""

    # SecretStr hides the value in repr(), logs and error messages.
    jwt_secret: SecretStr
    jwt_expire_minutes: int = Field(ge=1, le=MAX_JWT_EXPIRE_MINUTES)

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_is_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"must be at least {MIN_JWT_SECRET_LENGTH} characters long"
            )
        return value


class SeedSettings(DatabaseSettings):
    """The seed step. It signs no token, so it needs no secret."""

    seed_users: bool = False
    users_csv_path: Path = Path("/data/users_export.csv")


@lru_cache  # read settings only once
def get_settings():
    return Settings()


@lru_cache
def get_database_settings():
    return DatabaseSettings()


@lru_cache
def get_seed_settings():
    return SeedSettings()
