import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse

from ultima_harness.agent.runner import AgentRunner
from ultima_harness.config import AuthSettings, HarnessSettings
from ultima_harness.dependencies import get_current_user_id
from ultima_harness.exceptions import InvalidTokenError
from ultima_harness.llm.factory import open_language_model
from ultima_harness.routers import health, runs
from ultima_harness.schemas.error import ErrorResponse
from ultima_harness.security.tokens import AccessTokenVerifier, load_public_key
from ultima_harness.tools.base import ToolRegistry
from ultima_harness.tools.current_time import CURRENT_TIME

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings = HarnessSettings()
    public_key = load_public_key(AuthSettings().jwt_public_key_file)
    app.state.token_verifier = AccessTokenVerifier(public_key)

    async with open_language_model(settings) as model:
        app.state.agent_runner = AgentRunner(
            model=model,
            tools=ToolRegistry([CURRENT_TIME]),
            max_turns=settings.max_turns,
        )
        logger.info("Using model %s from %s", settings.model, settings.provider)
        yield


async def handle_invalid_token(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content=ErrorResponse(detail=str(error)).model_dump(),
        headers={"WWW-Authenticate": "Bearer"},
    )


def create_protected_router() -> APIRouter:
    """Всё, что подключено сюда, требует токен. Новые роутеры добавлять здесь."""
    router = APIRouter(
        dependencies=[Depends(get_current_user_id)],
        responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}},
    )
    router.include_router(runs.router)
    return router


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    app = FastAPI(title="ultimaGPT Harness", lifespan=lifespan)
    app.add_exception_handler(InvalidTokenError, handle_invalid_token)
    app.include_router(health.router)
    app.include_router(create_protected_router())
    return app
