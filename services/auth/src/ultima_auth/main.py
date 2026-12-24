import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ultima_auth.config import AuthSettings, load_database_settings
from ultima_auth.db.session import create_engine, create_session_factory
from ultima_auth.dependencies import Resources
from ultima_auth.error_handlers import register_error_handlers
from ultima_auth.routers import auth, health, users
from ultima_auth.security.keys import load_private_key
from ultima_auth.security.passwords import PasswordHasher
from ultima_auth.security.tokens import AccessTokens


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings = AuthSettings()
    private_key = load_private_key(settings.jwt_private_key_file)
    engine = create_engine(load_database_settings().url)
    app.state.resources = Resources(
        session_factory=create_session_factory(engine),
        passwords=PasswordHasher(),
        access_tokens=AccessTokens(private_key, settings.access_token_ttl),
        refresh_token_ttl=settings.refresh_token_ttl,
    )
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    app = FastAPI(title="ultimaGPT Auth", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    return app
