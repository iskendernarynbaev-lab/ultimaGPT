"""Служебные команды: ключ подписи и администраторы."""

import argparse
import asyncio
import getpass
import logging
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from pydantic import ValidationError

from ultima_auth.config import AuthSettings, load_database_settings
from ultima_auth.db.session import create_engine, create_session_factory
from ultima_auth.exceptions import ServiceError
from ultima_auth.models import Role
from ultima_auth.repositories.refresh_token import RefreshTokenRepository
from ultima_auth.repositories.user import UserRepository
from ultima_auth.schemas.user import UserCreate
from ultima_auth.security.keys import (
    export_public_key,
    generate_private_key,
    load_private_key,
)
from ultima_auth.security.passwords import PasswordHasher
from ultima_auth.services.user import UserService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _user_service() -> AsyncGenerator[UserService]:
    engine = create_engine(load_database_settings().url)
    try:
        async with create_session_factory(engine)() as session:
            yield UserService(
                session=session,
                users=UserRepository(session),
                refresh_tokens=RefreshTokenRepository(session),
                passwords=PasswordHasher(),
            )
    finally:
        await engine.dispose()


async def create_admin(admin: UserCreate) -> None:
    async with _user_service() as service:
        await service.create(admin.email, admin.password.get_secret_value(), admin.role)


async def grant_admin(email: str) -> bool:
    async with _user_service() as service:
        # Email хранится в нижнем регистре.
        return await service.grant_admin(email.strip().lower())


def _run_create_admin(email: str) -> int:
    # Пароль не передаётся аргументом, чтобы не остаться в истории терминала.
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        logger.error("Passwords do not match")
        return 1
    try:
        admin = UserCreate.model_validate(
            {"email": email, "password": password, "role": Role.ADMIN}
        )
        asyncio.run(create_admin(admin))
    except ValidationError as error:
        for item in error.errors(include_input=False):
            logger.error("%s: %s", ".".join(map(str, item["loc"])), item["msg"])
        return 1
    except ServiceError as error:
        logger.error("%s", error)
        return 1
    return 0


def _run_grant_admin(email: str) -> int:
    if not asyncio.run(grant_admin(email)):
        logger.error("User with this email not found. Register first")
        return 1
    # Роль записана в токене, а он обновляется не сразу.
    logger.info("Done. Log out and log in again to get the new rights")
    return 0


def _run_generate_key() -> int:
    settings = AuthSettings()
    if settings.jwt_private_key_file.exists():
        logger.info("JWT key %s already exists", settings.jwt_private_key_file)
    else:
        generate_private_key(settings.jwt_private_key_file)
        logger.info("JWT key %s created", settings.jwt_private_key_file)
    # Всегда выводим из закрытого: так пара не может разойтись.
    export_public_key(
        load_private_key(settings.jwt_private_key_file), settings.jwt_public_key_file
    )
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="ultima_auth.cli", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate-key")
    commands.add_parser("create-admin").add_argument("--email", required=True)
    commands.add_parser("grant-admin").add_argument("--email", required=True)
    arguments = parser.parse_args()

    if arguments.command == "generate-key":
        return _run_generate_key()
    if arguments.command == "grant-admin":
        return _run_grant_admin(arguments.email)
    return _run_create_admin(arguments.email)


if __name__ == "__main__":
    sys.exit(main())
