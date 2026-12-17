from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_JWT_SECRET_LENGTH = 32
MAX_JWT_EXPIRE_MINUTES = 24 * 60


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="API_",
        # Keep rejected values out of errors: they may be secrets.
        hide_input_in_errors=True,
    )
    database_url: str
    # SecretStr hides the value in repr(), logs and error messages.
    jwt_secret: SecretStr
    jwt_expire_minutes: int = Field(ge=1, le=MAX_JWT_EXPIRE_MINUTES)

    seed_users: bool = False
    users_csv_path: Path = Path("/data/users_export.csv")

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_is_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"must be at least {MIN_JWT_SECRET_LENGTH} characters long"
            )
        return value


@lru_cache  # read settings only once
def get_settings():
    return Settings()
