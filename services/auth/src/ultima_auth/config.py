from datetime import timedelta
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="POSTGRES_", env_file=".env", extra="ignore"
    )

    host: str
    port: int
    user: str
    password: SecretStr
    db: str

    @property
    def url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.db,
        )


def load_database_settings() -> DatabaseSettings:
    # Pyright не знает, что значения полей приходят из окружения.
    return DatabaseSettings()  # pyright: ignore[reportCallIssue]


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AUTH_", env_file=".env", extra="ignore"
    )

    jwt_private_key_file: Path = Path(".secrets/auth_jwt_private.pem")
    jwt_public_key_file: Path = Path(".secrets/auth_jwt_public.pem")
    access_token_ttl: timedelta = timedelta(minutes=15)
    refresh_token_ttl: timedelta = timedelta(days=30)
