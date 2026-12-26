import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, Depends, FastAPI, status

from ultima_rag.config import (
    AtlassianSettings,
    AuthSettings,
    EncryptionSettings,
    load_database_settings,
)
from ultima_rag.confluence import ConfluenceClient
from ultima_rag.db.session import create_engine, create_session_factory
from ultima_rag.dependencies import get_current_user_id
from ultima_rag.error_handlers import register_error_handlers
from ultima_rag.routers import confluence, health
from ultima_rag.schemas.error import ErrorResponse
from ultima_rag.security.encryption import Cipher, load_master_key
from ultima_rag.security.tokens import AccessTokenVerifier, load_public_key

ATLASSIAN_TIMEOUT_SECONDS = 10


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    public_key = load_public_key(AuthSettings().jwt_public_key_file)
    app.state.token_verifier = AccessTokenVerifier(public_key)
    app.state.cipher = Cipher(load_master_key(EncryptionSettings().master_key_file))
    engine = create_engine(load_database_settings().url)
    app.state.session_factory = create_session_factory(engine)
    try:
        async with httpx.AsyncClient(timeout=ATLASSIAN_TIMEOUT_SECONDS) as http:
            app.state.confluence = _create_confluence(http, AtlassianSettings())
            yield
    finally:
        await engine.dispose()


def _create_confluence(
    http: httpx.AsyncClient, settings: AtlassianSettings
) -> ConfluenceClient | None:
    if not settings.client_id:
        return None
    return ConfluenceClient(
        http,
        client_id=settings.client_id,
        client_secret=settings.client_secret.get_secret_value(),
    )


def create_protected_router() -> APIRouter:
    """Всё, что подключено сюда, требует токен. Новые роутеры добавлять здесь."""
    router = APIRouter(
        dependencies=[Depends(get_current_user_id)],
        responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}},
    )
    router.include_router(confluence.router)
    return router


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    app = FastAPI(title="ultimaGPT RAG", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(create_protected_router())
    return app
