import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, status

from ultima_rag.config import AuthSettings
from ultima_rag.dependencies import get_current_user_id
from ultima_rag.error_handlers import register_error_handlers
from ultima_rag.resources import open_resources
from ultima_rag.routers import confluence, health, search
from ultima_rag.schemas.error import ErrorResponse
from ultima_rag.security.tokens import AccessTokenVerifier, load_public_key

# Вопрос пользователя ждать не должен: без вектора останется поиск по словам.
EMBEDDING_TIMEOUT_SECONDS = 20


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    public_key = load_public_key(AuthSettings().jwt_public_key_file)
    app.state.token_verifier = AccessTokenVerifier(public_key)
    async with open_resources(embedding_timeout=EMBEDDING_TIMEOUT_SECONDS) as resources:
        app.state.resources = resources
        yield


def create_protected_router() -> APIRouter:
    """Всё, что подключено сюда, требует токен. Новые роутеры добавлять здесь."""
    router = APIRouter(
        dependencies=[Depends(get_current_user_id)],
        responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}},
    )
    router.include_router(confluence.router)
    router.include_router(search.router)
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
