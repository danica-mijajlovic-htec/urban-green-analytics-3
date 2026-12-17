from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    # What the seed needs, so it never has to hold the token secret.
    model_config = SettingsConfigDict(env_prefix="API_")
    database_url: str


class Settings(DatabaseSettings):
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_expire_minutes: int = Field(default=30, gt=0)


@lru_cache  # read settings only once
def get_database_settings():
    return DatabaseSettings()


@lru_cache
def get_settings():
    return Settings()
