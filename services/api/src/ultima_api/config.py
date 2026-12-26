from pathlib import Path

from pydantic import Field, SecretStr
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

    jwt_public_key_file: Path = Path(".secrets/auth_jwt_public.pem")


class StorageSettings(BaseSettings):
    """Любой сервер с API S3. Локально его поднимает make up или make storage-up."""

    model_config = SettingsConfigDict(env_prefix="S3_", env_file=".env", extra="ignore")

    endpoint_url: str = "http://127.0.0.1:8333"
    region: str = "us-east-1"
    bucket: str = "ultima-files"
    access_key: str
    secret_key: SecretStr


def load_storage_settings() -> StorageSettings:
    # Pyright не знает, что значения полей приходят из окружения.
    return StorageSettings()  # pyright: ignore[reportCallIssue]


class ChatSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="API_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    harness_url: str = "http://127.0.0.1:8002"
    # Дольше ответ не ждём: зависший запуск не должен занимать диалог навсегда.
    run_timeout_seconds: int = Field(default=600, ge=1)
