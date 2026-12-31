from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ultima_harness.exceptions import (
    ApprovalNotFoundError,
    InvalidTokenError,
    KeyRejectedError,
    KeyRequiredError,
    ProviderUnavailableError,
    ServiceError,
    StoredKeyUnreadableError,
    UnknownModelError,
)
from ultima_harness.schemas.error import CodedErrorResponse, ErrorResponse

STATUS_BY_ERROR: dict[type[ServiceError], int] = {
    ApprovalNotFoundError: status.HTTP_404_NOT_FOUND,
    UnknownModelError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    KeyRejectedError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    KeyRequiredError: status.HTTP_409_CONFLICT,
    StoredKeyUnreadableError: status.HTTP_409_CONFLICT,
    ProviderUnavailableError: status.HTTP_502_BAD_GATEWAY,
}


async def handle_invalid_token(_: Request, error: InvalidTokenError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content=ErrorResponse(detail=str(error)).model_dump(),
        headers={"WWW-Authenticate": "Bearer"},
    )


async def handle_service_error(_: Request, error: ServiceError) -> JSONResponse:
    return JSONResponse(
        status_code=STATUS_BY_ERROR[type(error)],
        content=CodedErrorResponse(detail=str(error), code=error.code).model_dump(),
    )


async def handle_validation_error(
    _: Request, error: RequestValidationError
) -> JSONResponse:
    # Стандартный ответ FastAPI повторяет присланные данные, то есть и ключ.
    details = [
        {"type": item["type"], "loc": item["loc"], "msg": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": details}
    )


def register_error_handlers(app: FastAPI) -> None:
    app.exception_handler(InvalidTokenError)(handle_invalid_token)
    app.exception_handler(ServiceError)(handle_service_error)
    app.exception_handler(RequestValidationError)(handle_validation_error)
