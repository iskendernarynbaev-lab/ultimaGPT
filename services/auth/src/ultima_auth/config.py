from datetime import timedelta
from pathlib import Path
from typing import Self

from pydantic import SecretStr, model_validator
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


class GoogleSettings(BaseSettings):
    """Вход через Google. С пустыми значениями он выключен."""

    model_config = SettingsConfigDict(
        env_prefix="GOOGLE_", env_file=".env", extra="ignore"
    )

    client_id: str = ""
    client_secret: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def _check_both_or_none(self) -> Self:
        if bool(self.client_id) != bool(self.client_secret.get_secret_value()):
            raise ValueError(
                "Expected both GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET, got only one"
            )
        return self
