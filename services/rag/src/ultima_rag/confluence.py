"""Запросы к Atlassian: токены (OAuth 2.0) и чтение Confluence Cloud."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from ultima_rag.exceptions import (
    ConfluenceRejectedError,
    ConfluenceUnavailableError,
    ReconnectRequiredError,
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


class _TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int


class _TokenError(BaseModel):
    error: str


class _Resource(Site):
    scopes: list[str]


class _SpaceLinks(BaseModel):
    webui: str = ""


class _Space(BaseModel):
    id: str
    key: str
    name: str
    type: str = ""
    links: _SpaceLinks = Field(alias="_links", default_factory=_SpaceLinks)


class _PageLinks(BaseModel):
    next: str | None = None


class _SpacesPage(BaseModel):
    results: list[_Space]
    links: _PageLinks = Field(alias="_links", default_factory=_PageLinks)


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
        path = f"/ex/confluence/{quote(site.id, safe='')}/wiki/api/v2/spaces"
        params: dict[str, str | int] = {"limit": PAGE_SIZE, "status": "current"}
        spaces: list[Space] = []
        for _ in range(MAX_PAGES):
            content = await self._get(path, access_token, params)
            try:
                page = _SpacesPage.model_validate_json(content)
            except ValidationError as error:
                raise ConfluenceUnavailableError from error
            spaces += [
                Space(
                    site_id=site.id,
                    id=item.id,
                    key=item.key,
                    name=item.name,
                    type=item.type,
                    url=f"{site.url}/wiki{item.links.webui}",
                )
                for item in page.results
            ]
            # Из ссылки берём только курсор: токен не должен уйти по чужому адресу.
            cursor = parse_qs(urlsplit(page.links.next or "").query).get("cursor")
            if not cursor:
                return spaces
            params["cursor"] = cursor[0]
        logger.warning("Site has more than %s spaces, the rest is skipped", len(spaces))
        return spaces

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
        params: dict[str, Any] | None = None,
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
        if not response.is_success:
            logger.warning("Atlassian returned %s", response.status_code)
            raise ConfluenceUnavailableError
        return response.content


def _read_error(response: httpx.Response) -> str:
    try:
        return _TokenError.model_validate_json(response.content).error
    except ValidationError:
        return "unexpected response"


def _fields(error: ValidationError) -> list[str]:
    return [".".join(map(str, item["loc"])) for item in error.errors()]
