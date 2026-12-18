from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """What anything that uses the database needs, the seed included."""

    model_config = SettingsConfigDict(env_prefix="API_")
    database_url: str


class Settings(DatabaseSettings):
    """What the API needs: the database plus the token settings."""

    jwt_secret: SecretStr
    access_token_minutes: int = Field(default=15, ge=1)

    @field_validator("jwt_secret")
    @classmethod
    def secret_is_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("must be at least 32 characters long")
        return value


@lru_cache  # read settings only once
def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()


@lru_cache  # read settings only once
def get_settings() -> Settings:
    return Settings()
