import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from ultima_auth.config import AuthSettings, GoogleSettings, load_database_settings
from ultima_auth.db.session import create_engine, create_session_factory
from ultima_auth.dependencies import Resources
from ultima_auth.error_handlers import register_error_handlers
from ultima_auth.google import GoogleClient
from ultima_auth.routers import auth, google, health, users
from ultima_auth.security.keys import load_private_key
from ultima_auth.security.passwords import PasswordHasher
from ultima_auth.security.tokens import AccessTokens, GoogleLinkTokens

GOOGLE_TIMEOUT_SECONDS = 10


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings = AuthSettings()
    google_settings = GoogleSettings()
    private_key = load_private_key(settings.jwt_private_key_file)
    http = httpx.AsyncClient(timeout=GOOGLE_TIMEOUT_SECONDS)
    engine = create_engine(load_database_settings().url)
    app.state.resources = Resources(
        session_factory=create_session_factory(engine),
        passwords=PasswordHasher(),
        access_tokens=AccessTokens(private_key, settings.access_token_ttl),
        refresh_token_ttl=settings.refresh_token_ttl,
        google_link_tokens=GoogleLinkTokens(private_key),
        google=_create_google_client(http, google_settings),
    )
    try:
        yield
    finally:
        await http.aclose()
        await engine.dispose()


def _create_google_client(
    http: httpx.AsyncClient, settings: GoogleSettings
) -> GoogleClient | None:
    if not settings.client_id:
        return None
    return GoogleClient(
        http,
        client_id=settings.client_id,
        client_secret=settings.client_secret.get_secret_value(),
    )


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    app = FastAPI(title="ultimaGPT Auth", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(google.router)
    app.include_router(users.router)
    return app
