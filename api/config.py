from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="API_")
    database_url: str
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_expire_minutes: int = Field(default=15, gt=0, le=60)
    users_csv: str = "data/users_export.csv"


@lru_cache  # read settings only once
def get_settings():
    return Settings()
