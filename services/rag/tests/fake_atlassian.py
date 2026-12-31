"""Atlassian в памяти: одноразовые коды и refresh-токены, сайты, разделы."""

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs

import httpx

from ultima_rag.confluence import SPACE_SCOPE, ConfluenceClient

CLIENT_SECRET = "atlassian-secret"  # noqa: S105 - значение только для тестов
REDIRECT_URI = "http://localhost:3000/connect/confluence"


def space(id_: str, name: str, type_: str = "global") -> dict[str, Any]:
    links = {"webui": f"/spaces/K{id_}"}
    return {"id": id_, "key": f"K{id_}", "name": name, "type": type_, "_links": links}


class FakeAtlassian:
    def __init__(self) -> None:
        self.codes = {"good-code"}
        self.expires_in = 3600
        self.is_down = False
        self.revoked = False
        self.sites = [self.site("site-1", "Команда")]
        self.spaces = {"site-1": [space("1", "RAG Test"), space("2", "HR")]}
        self.page_size = 250
        # Страницы по разделам: id, название, версия и содержимое.
        self.pages: dict[str, dict[str, dict[str, Any]]] = {"1": {}, "2": {}}
        self.on_page: Callable[[], None] = lambda: None
        self.requests: list[httpx.Request] = []
        self._issued = 0
        self._access = ""
        self._refresh = ""

    @staticmethod
    def site(id_: str, name: str, scope: str = SPACE_SCOPE) -> dict[str, Any]:
        url = f"https://{id_}.atlassian.net"
        return {"id": id_, "name": name, "url": url, "scopes": [scope]}

    def put_page(self, id_: str, title: str, body: str, space_id: str = "1") -> None:
        """Создать страницу или новую версию существующей."""
        pages = self.pages[space_id]
        version = pages[id_]["version"] + 1 if id_ in pages else 1
        pages[id_] = {"title": title, "version": version, "body": body}

    def client(self) -> ConfluenceClient:
        http = httpx.AsyncClient(transport=httpx.MockTransport(self._handle))
        return ConfluenceClient(http, client_id="my-app", client_secret=CLIENT_SECRET)

    @property
    def refreshes(self) -> int:
        return sum(b'"refresh_token"' in request.content for request in self.requests)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.is_down:
            raise httpx.ConnectError("down")
        if request.url.host == "auth.atlassian.com":
            return self._issue(json.loads(request.content))
        assert request.url.host == "api.atlassian.com"
        authorization = request.headers["Authorization"]
        if self.revoked or authorization != f"Bearer {self._access}":
            return httpx.Response(401)
        if request.url.path == "/oauth/token/accessible-resources":
            return httpx.Response(200, json=self.sites)
        match request.url.path.split("/wiki/api/v2/")[1].split("/"):
            case ["spaces"]:
                return self._list_spaces(request)
            case ["spaces", space_id, "pages"]:
                return self._list_pages(request, space_id)
            case ["pages", page_id]:
                return self._get_page(request, page_id)
            case path:
                raise AssertionError(f"Unexpected path {path}")

    def _issue(self, body: dict[str, str]) -> httpx.Response:
        assert body["client_secret"] == CLIENT_SECRET
        if body["grant_type"] == "authorization_code":
            allowed = body["code"] in self.codes
            allowed = allowed and body["redirect_uri"] == REDIRECT_URI
            self.codes.discard(body["code"])
        else:
            allowed = not self.revoked and body["refresh_token"] == self._refresh
        if not allowed:
            return httpx.Response(403, json={"error": "invalid_grant"})
        self._issued += 1
        self._access = f"access-{self._issued}"
        self._refresh = f"refresh-{self._issued}"
        tokens = {"access_token": self._access, "refresh_token": self._refresh}
        return httpx.Response(200, json={**tokens, "expires_in": self.expires_in})

    def _list_spaces(self, request: httpx.Request) -> httpx.Response:
        site_id = request.url.path.split("/")[3]
        path = f"/ex/confluence/{site_id}/wiki/api/v2/spaces"
        assert request.url.path == path
        return self._paginate(request, self.spaces[site_id])

    def _list_pages(self, request: httpx.Request, space_id: str) -> httpx.Response:
        if space_id not in self.pages:
            return httpx.Response(404)
        pages = [
            {
                "id": id_,
                "title": page["title"],
                "version": {"number": page["version"]},
                "_links": {"webui": f"/pages/{id_}"},
            }
            for id_, page in self.pages[space_id].items()
        ]
        return self._paginate(request, pages)

    def _get_page(self, request: httpx.Request, page_id: str) -> httpx.Response:
        assert request.url.params["body-format"] == "storage"
        self.on_page()
        for pages in self.pages.values():
            if page_id in pages:
                storage = {"value": pages[page_id]["body"]}
                return httpx.Response(200, json={"body": {"storage": storage}})
        return httpx.Response(404)

    def _paginate(
        self, request: httpx.Request, items: list[dict[str, Any]]
    ) -> httpx.Response:
        query = parse_qs(request.url.query.decode())
        start = int(query.get("cursor", ["0"])[0])
        end = start + self.page_size
        # Чужой адрес: клиент должен взять из ссылки только курсор.
        following = {"next": f"https://evil.test/spaces?cursor={end}"}
        links = following if end < len(items) else {}
        return httpx.Response(200, json={"results": items[start:end], "_links": links})
