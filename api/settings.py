"""Configuration of the API, read from the environment."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting is an environment variable starting with API_.

    The prefix keeps the API's configuration separate from every
    other service, even when two services hold the same value.
    """

    model_config = SettingsConfigDict(
        env_prefix="API_",
        # Convenience for running the API outside Docker. The file
        # also holds POSTGRES_ and SIMULATOR_ variables, which the
        # API must ignore instead of rejecting.
        env_file=".env",
        extra="ignore",
    )

    # SecretStr keeps the password out of logs and repr output.
    database_url: SecretStr
