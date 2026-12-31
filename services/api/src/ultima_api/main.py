import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse

from ultima_api.config import (
    AuthSettings,
    ChatSettings,
    load_database_settings,
    load_storage_settings,
)
from ultima_api.db.session import create_engine, create_session_factory
from ultima_api.dependencies import get_current_user_id
from ultima_api.exceptions import (
    ConflictError,
    InvalidTokenError,
    NotFoundError,
    StorageUnavailableError,
)
from ultima_api.harness.client import HarnessClient, create_harness_http_client
from ultima_api.routers import (
    agents,
    attachments,
    conversations,
    health,
    messages,
    usage,
)
from ultima_api.schemas.error import ErrorResponse
from ultima_api.security.tokens import AccessTokenVerifier, load_public_key
from ultima_api.services.chat import ChatService
from ultima_api.services.file_cleanup import FileCleanup
from ultima_api.storage import FileStorage, create_s3_store

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    public_key = load_public_key(AuthSettings().jwt_public_key_file)
    app.state.token_verifier = AccessTokenVerifier(public_key)
    engine = create_engine(load_database_settings().url)
    session_factory = create_session_factory(engine)
    app.state.session_factory = session_factory
    storage = FileStorage(create_s3_store(load_storage_settings()))
    app.state.file_storage = storage
    cleanup = FileCleanup(session_factory, storage)
    app.state.file_cleanup = cleanup
    cleanup_task = asyncio.create_task(cleanup.run_forever())
    settings = ChatSettings()
    try:
        async with create_harness_http_client(settings.harness_url) as http:
            chat_service = ChatService(
                session_factory,
                HarnessClient(http),
                storage,
                run_timeout=timedelta(seconds=settings.run_timeout_seconds),
            )
            app.state.chat_service = chat_service
            yield
            await chat_service.wait_for_replies()
    finally:
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task
        await engine.dispose()


async def handle_not_found(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content=ErrorResponse(detail=str(error)).model_dump(),
    )


async def handle_conflict(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content=ErrorResponse(detail=str(error)).model_dump(),
    )


async def handle_invalid_token(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content=ErrorResponse(detail=str(error)).model_dump(),
        headers={"WWW-Authenticate": "Bearer"},
    )


async def handle_storage_unavailable(_: Request, error: Exception) -> JSONResponse:
    logger.error("File storage failed", exc_info=error)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=ErrorResponse(detail=str(error)).model_dump(),
    )


def create_protected_router() -> APIRouter:
    """Всё, что подключено сюда, требует токен. Новые роутеры добавлять здесь."""
    router = APIRouter(
        dependencies=[Depends(get_current_user_id)],
        responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}},
    )
    router.include_router(agents.router)
    router.include_router(conversations.router)
    router.include_router(messages.router)
    router.include_router(attachments.router)
    router.include_router(usage.router)
    return router


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    app = FastAPI(title="ultimaGPT API", lifespan=lifespan)
    app.add_exception_handler(NotFoundError, handle_not_found)
    app.add_exception_handler(ConflictError, handle_conflict)
    app.add_exception_handler(InvalidTokenError, handle_invalid_token)
    app.add_exception_handler(StorageUnavailableError, handle_storage_unavailable)
    app.include_router(health.router)
    app.include_router(create_protected_router())
    return app
