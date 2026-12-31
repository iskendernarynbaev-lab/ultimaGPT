"""Запросы к Atlassian: токены (OAuth 2.0) и чтение Confluence Cloud."""

import logging
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from urllib.parse import parse_qs, quote, urlsplit

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from ultima_rag.exceptions import (
    ConfluenceRejectedError,
    ConfluenceUnavailableError,
    PageUnavailableError,
    ReconnectRequiredError,
    ServiceError,
    SpaceUnavailableError,
)

TOKEN_URL = "https://auth.atlassian.com/oauth/token"  # noqa: S105 - адрес, не секрет
API_URL = "https://api.atlassian.com"
# Сайт может быть выдан и для Jira: отличаем по этому праву.
SPACE_SCOPE = "read:space:confluence"
PAGE_SIZE = 250
# Предохранитель от бесконечной постраничной выдачи.
MAX_PAGES = 40

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Tokens:
    access: str
    # Одноразовый: при каждом обновлении Atlassian выдаёт новый.
    refresh: str
    expires_at: datetime


class Site(BaseModel):
    id: str
    name: str
    url: str


@dataclass(frozen=True, slots=True)
class Space:
    site_id: str
    id: str
    key: str
    name: str
    type: str
    url: str


@dataclass(frozen=True, slots=True)
class Page:
    id: str
    title: str
    version: int
    url: str


class _TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int


class _TokenError(BaseModel):
    error: str


class _Resource(Site):
    scopes: list[str]


class _WebLink(BaseModel):
    webui: str = ""


class _Space(BaseModel):
    id: str
    key: str
    name: str
    type: str = ""
    links: _WebLink = Field(alias="_links", default_factory=_WebLink)


class _PageLinks(BaseModel):
    next: str | None = None


class _AnyPage(BaseModel):
    links: _PageLinks = Field(alias="_links", default_factory=_PageLinks)


class _SpacesPage(BaseModel):
    results: list[_Space]


class _Version(BaseModel):
    number: int


class _Page(BaseModel):
    id: str
    title: str
    version: _Version
    links: _WebLink = Field(alias="_links", default_factory=_WebLink)


class _PagesPage(BaseModel):
    results: list[_Page]


class _Storage(BaseModel):
    value: str


class _Body(BaseModel):
    storage: _Storage


class _PageContent(BaseModel):
    body: _Body


_RESOURCES = TypeAdapter(list[_Resource])


class ConfluenceClient:
    def __init__(
        self, http: httpx.AsyncClient, *, client_id: str, client_secret: str
    ) -> None:
        self._http = http
        self.client_id = client_id
        self._client_secret = client_secret

    async def exchange(self, *, code: str, redirect_uri: str) -> Tokens:
        """Обменять одноразовый код. redirect_uri Atlassian сверяет со своим."""
        return await self._request_tokens(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            refused=ConfluenceRejectedError,
        )

    async def refresh(self, refresh_token: str) -> Tokens:
        return await self._request_tokens(
            {"grant_type": "refresh_token", "refresh_token": refresh_token},
            refused=ReconnectRequiredError,
        )

    async def list_sites(self, access_token: str) -> list[Site]:
        """Сайты Confluence, к которым пользователь дал доступ."""
        content = await self._get("/oauth/token/accessible-resources", access_token)
        try:
            resources = _RESOURCES.validate_json(content)
        except ValidationError as error:
            raise ConfluenceUnavailableError from error
        return [
            Site(id=item.id, name=item.name, url=item.url)
            for item in resources
            if SPACE_SCOPE in item.scopes
        ]

    async def list_spaces(self, access_token: str, site: Site) -> list[Space]:
        params = {"status": "current"}
        return [
            Space(
                site_id=site.id,
                id=item.id,
                key=item.key,
                name=item.name,
                type=item.type,
                url=f"{site.url}/wiki{item.links.webui}",
            )
            async for content in self._paginate(site, "/spaces", access_token, params)
            for item in _parse(_SpacesPage, content).results
        ]

    async def list_pages(
        self, access_token: str, site: Site, space_id: str
    ) -> list[Page]:
        """Опубликованные страницы раздела без содержимого."""
        path = f"/spaces/{quote(space_id, safe='')}/pages"
        params = {"status": "current"}
        return [
            Page(
                id=item.id,
                title=item.title,
                version=item.version.number,
                url=f"{site.url}/wiki{item.links.webui}",
            )
            async for content in self._paginate(site, path, access_token, params)
            for item in _parse(_PagesPage, content).results
        ]

    async def get_page_content(
        self, access_token: str, site: Site, page_id: str
    ) -> str:
        """Содержимое страницы в разметке Confluence (storage format)."""
        content = await self._get(
            f"{_api_path(site)}/pages/{quote(page_id, safe='')}",
            access_token,
            {"body-format": "storage"},
            missing=PageUnavailableError,
        )
        return _parse(_PageContent, content).body.storage.value

    async def _paginate(
        self, site: Site, path: str, access_token: str, params: dict[str, str]
    ) -> AsyncGenerator[bytes]:
        query = {**params, "limit": str(PAGE_SIZE)}
        for _ in range(MAX_PAGES):
            content = await self._get(
                _api_path(site) + path,
                access_token,
                query,
                missing=SpaceUnavailableError,
            )
            yield content
            # Из ссылки берём только курсор: токен не должен уйти по чужому адресу.
            following = _parse(_AnyPage, content).links.next or ""
            cursor = parse_qs(urlsplit(following).query).get("cursor")
            if not cursor:
                return
            query["cursor"] = cursor[0]
        logger.warning("%s has more than %s pages of results", path, MAX_PAGES)

    async def _request_tokens(
        self,
        grant: dict[str, str],
        *,
        refused: type[ConfluenceRejectedError | ReconnectRequiredError],
    ) -> Tokens:
        payload = {
            **grant,
            "client_id": self.client_id,
            "client_secret": self._client_secret,
        }
        try:
            response = await self._http.post(TOKEN_URL, json=payload)
        except httpx.HTTPError as error:
            logger.warning("Atlassian is unreachable: %s", type(error).__name__)
            raise ConfluenceUnavailableError from error
        if not response.is_success:
            reason = _read_error(response)
            logger.warning("Atlassian returned %s: %s", response.status_code, reason)
            if reason == "invalid_grant":
                raise refused
            raise ConfluenceUnavailableError
        try:
            tokens = _TokenResponse.model_validate_json(response.content)
        except ValidationError as error:
            # Без from: текст ошибки Pydantic содержит присланные токены.
            logger.warning("Unexpected token response: %s", _fields(error))
            raise ConfluenceUnavailableError from None
        return Tokens(
            access=tokens.access_token,
            refresh=tokens.refresh_token,
            expires_at=datetime.now(UTC) + timedelta(seconds=tokens.expires_in),
        )

    async def _get(
        self,
        path: str,
        access_token: str,
        params: dict[str, str] | None = None,
        *,
        missing: type[ServiceError] = ConfluenceUnavailableError,
    ) -> bytes:
        try:
            response = await self._http.get(
                API_URL + path,
                params=params,
                headers={"Authorization": f"Bearer {access_token}"},
            )
        except httpx.HTTPError as error:
            logger.warning("Atlassian is unreachable: %s", type(error).__name__)
            raise ConfluenceUnavailableError from error
        if response.status_code == HTTPStatus.UNAUTHORIZED:
            # Токен ещё не истёк, значит, доступ отозвали.
            raise ReconnectRequiredError
        if response.status_code == HTTPStatus.NOT_FOUND:
            raise missing
        if not response.is_success:
            logger.warning("Atlassian returned %s", response.status_code)
            raise ConfluenceUnavailableError
        return response.content


def _api_path(site: Site) -> str:
    return f"/ex/confluence/{quote(site.id, safe='')}/wiki/api/v2"


def _parse[T: BaseModel](model: type[T], content: bytes) -> T:
    try:
        return model.model_validate_json(content)
    except ValidationError as error:
        # Без from: в тексте ошибки Pydantic есть содержимое страниц.
        logger.warning("Unexpected Confluence response: %s", _fields(error))
        raise ConfluenceUnavailableError from None


def _read_error(response: httpx.Response) -> str:
    try:
        return _TokenError.model_validate_json(response.content).error
    except ValidationError:
        return "unexpected response"


def _fields(error: ValidationError) -> list[str]:
    return [".".join(map(str, item["loc"])) for item in error.errors()]
