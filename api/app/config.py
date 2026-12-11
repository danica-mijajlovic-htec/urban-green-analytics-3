from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="API_")
    database_url: str


@lru_cache  # read settings only once
def get_settings():
    return Settings()
