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

    jwt_public_key_file: Path = Path(".secrets/auth_jwt_public.pem")


class EncryptionSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RAG_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    master_key_file: Path = Path(".secrets/rag_master.key")


class EmbeddingSettings(BaseSettings):
    """Сервер эмбеддингов с API OpenAI. По умолчанию Ollama на этом компьютере."""

    model_config = SettingsConfigDict(
        env_prefix="EMBEDDINGS_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    base_url: str = "http://127.0.0.1:11434/v1"
    # Другая модель заново обработает все страницы. Размер вектора должен быть 1024.
    model: str = "bge-m3"


class AtlassianSettings(BaseSettings):
    """Приложение Atlassian. С пустыми значениями Confluence не подключить."""

    model_config = SettingsConfigDict(
        env_prefix="ATLASSIAN_", env_file=".env", extra="ignore"
    )

    client_id: str = ""
    client_secret: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def check_both_or_none(self) -> Self:
        if bool(self.client_id) != bool(self.client_secret.get_secret_value()):
            raise ValueError(
                "Expected both ATLASSIAN_CLIENT_ID and ATLASSIAN_CLIENT_SECRET, "
                "got only one"
            )
        return self
