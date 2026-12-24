from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ultima_auth.exceptions import (
    EmailAlreadyExistsError,
    IncorrectPasswordError,
    InvalidCredentialsError,
    InvalidTokenError,
    PermissionDeniedError,
    SelfAdminChangeError,
    ServiceError,
    UserNotFoundError,
)
from ultima_auth.schemas.error import ErrorResponse

STATUS_BY_ERROR: dict[type[ServiceError], int] = {
    InvalidCredentialsError: status.HTTP_401_UNAUTHORIZED,
    InvalidTokenError: status.HTTP_401_UNAUTHORIZED,
    IncorrectPasswordError: status.HTTP_403_FORBIDDEN,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
    UserNotFoundError: status.HTTP_404_NOT_FOUND,
    EmailAlreadyExistsError: status.HTTP_409_CONFLICT,
    SelfAdminChangeError: status.HTTP_409_CONFLICT,
}


async def handle_service_error(_: Request, error: ServiceError) -> JSONResponse:
    status_code = STATUS_BY_ERROR[type(error)]
    is_unauthorized = status_code == status.HTTP_401_UNAUTHORIZED
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(detail=str(error)).model_dump(),
        headers={"WWW-Authenticate": "Bearer"} if is_unauthorized else None,
    )


async def handle_validation_error(
    _: Request, error: RequestValidationError
) -> JSONResponse:
    # Стандартный ответ FastAPI повторяет присланные данные, то есть и пароль.
    details = [
        {"type": item["type"], "loc": item["loc"], "msg": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": details}
    )


def register_error_handlers(app: FastAPI) -> None:
    app.exception_handler(ServiceError)(handle_service_error)
    app.exception_handler(RequestValidationError)(handle_validation_error)
