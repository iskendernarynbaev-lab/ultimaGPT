from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, SecretStr

from ultima_harness.models import KeyProvider


def _check_key(value: SecretStr) -> SecretStr:
    key = value.get_secret_value().strip()
    # Ключ уходит в HTTP-заголовок: другие символы там недопустимы.
    if not (key.isascii() and key.isprintable()) or " " in key:
        raise ValueError("key must contain only printable ASCII without spaces")
    if len(key) < 20:  # noqa: PLR2004 - короче ключей не бывает
        raise ValueError("key is too short")
    return SecretStr(key)


class KeySave(BaseModel):
    api_key: Annotated[SecretStr, Field(max_length=500), AfterValidator(_check_key)]


class KeyResponse(BaseModel):
    """Сам ключ не возвращается никогда."""

    provider: KeyProvider
    last_four: str | None
