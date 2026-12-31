from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, SecretStr

type Id = Annotated[str, Field(min_length=1, max_length=100)]


class ConnectRequest(BaseModel):
    code: Annotated[SecretStr, Field(min_length=1, max_length=4096)]
    redirect_uri: Annotated[str, Field(min_length=1, max_length=2048)]


class SiteResponse(BaseModel):
    id: str
    name: str
    url: str


class ConfluenceResponse(BaseModel):
    # Не секрет: виден в адресе страницы Atlassian. null – сервер не настроен.
    client_id: str | None
    # null: не подключён.
    sites: list[SiteResponse] | None


class SpaceResponse(BaseModel):
    site_id: str
    id: str
    key: str
    name: str
    # Личное пространство пользователя, а не раздел команды.
    personal: bool
    url: str
    selected: bool


class SpaceRef(BaseModel):
    site_id: Id
    id: Id


class SpaceSelection(BaseModel):
    spaces: Annotated[list[SpaceRef], Field(max_length=500)]


class SpaceSyncResponse(BaseModel):
    site_id: str
    id: str
    # Сколько страниц доступно поиску.
    pages: int
    # Ждёт загрузки или загружается прямо сейчас.
    pending: bool
    synced_at: datetime | None
    # Код последней неудачи.
    error: str | None
