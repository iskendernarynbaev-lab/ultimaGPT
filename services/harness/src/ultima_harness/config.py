from pathlib import Path

from pydantic import DirectoryPath, Field, SecretStr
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
        env_prefix="HARNESS_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    master_key_file: Path = Path(".secrets/harness_master.key")


class HarnessSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="HARNESS_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    # Предохранитель от бесконечного цикла и неожиданных расходов.
    max_turns: int = Field(default=20, ge=1)
    # Папка, с файлами которой работают агенты администратора. Пусто – не работают.
    workspace_dir: DirectoryPath | None = None
    # Поиск по документам пользователя.
    rag_url: str = "http://127.0.0.1:8003"


class OpenAISettings(BaseSettings):
    """Сервер для моделей openai_compatible. По умолчанию Ollama на этом компьютере."""

    model_config = SettingsConfigDict(
        env_prefix="OPENAI_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    base_url: str = "http://127.0.0.1:11434/v1"
    # Локальным серверам ключ не нужен, но SDK требует непустое значение.
    api_key: SecretStr = SecretStr("not-set")
