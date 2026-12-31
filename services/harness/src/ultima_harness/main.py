import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, status

from ultima_harness.agent.approvals import Approvals
from ultima_harness.config import (
    AuthSettings,
    EncryptionSettings,
    HarnessSettings,
    OpenAISettings,
    load_database_settings,
)
from ultima_harness.db.session import create_engine, create_session_factory
from ultima_harness.dependencies import get_current_user_id
from ultima_harness.error_handlers import register_error_handlers
from ultima_harness.llm.catalog import load_catalog
from ultima_harness.llm.factory import open_model_factory
from ultima_harness.rag import open_rag_client
from ultima_harness.routers import approvals, health, keys, models, runs, workspace
from ultima_harness.schemas.error import ErrorResponse
from ultima_harness.security.encryption import Cipher, load_master_key
from ultima_harness.security.tokens import AccessTokenVerifier, load_public_key


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    public_key = load_public_key(AuthSettings().jwt_public_key_file)
    app.state.token_verifier = AccessTokenVerifier(public_key)
    app.state.cipher = Cipher(load_master_key(EncryptionSettings().master_key_file))
    app.state.catalog = load_catalog()
    settings = HarnessSettings()
    app.state.max_turns = settings.max_turns
    app.state.workspace = settings.workspace_dir
    app.state.approvals = Approvals()
    engine = create_engine(load_database_settings().url)
    app.state.session_factory = create_session_factory(engine)
    try:
        async with (
            open_model_factory(OpenAISettings()) as model_factory,
            open_rag_client(settings.rag_url) as rag,
        ):
            app.state.model_factory = model_factory
            app.state.rag = rag
            yield
    finally:
        await engine.dispose()


def create_protected_router() -> APIRouter:
    """Всё, что подключено сюда, требует токен. Новые роутеры добавлять здесь."""
    router = APIRouter(
        dependencies=[Depends(get_current_user_id)],
        responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}},
    )
    router.include_router(approvals.router)
    router.include_router(keys.router)
    router.include_router(models.router)
    router.include_router(runs.router)
    router.include_router(workspace.router)
    return router


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    app = FastAPI(title="ultimaGPT Harness", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(create_protected_router())
    return app
