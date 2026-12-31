from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ultima_rag.exceptions import (
    ConfluenceDisabledError,
    ConfluenceRejectedError,
    ConfluenceUnavailableError,
    EmbeddingsUnavailableError,
    InvalidTokenError,
    NoSitesError,
    PageUnavailableError,
    ReconnectRequiredError,
    ServiceError,
    SpaceUnavailableError,
    UnknownSpaceError,
)
from ultima_rag.schemas.error import CodedErrorResponse, ErrorResponse

STATUS_BY_ERROR: dict[type[ServiceError], int] = {
    ConfluenceDisabledError: status.HTTP_404_NOT_FOUND,
    ConfluenceRejectedError: status.HTTP_400_BAD_REQUEST,
    ConfluenceUnavailableError: status.HTTP_502_BAD_GATEWAY,
    EmbeddingsUnavailableError: status.HTTP_502_BAD_GATEWAY,
    PageUnavailableError: status.HTTP_404_NOT_FOUND,
    SpaceUnavailableError: status.HTTP_404_NOT_FOUND,
    NoSitesError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    # Не 401: он означал бы, что закончилась сессия в самом ultimaGPT.
    ReconnectRequiredError: status.HTTP_409_CONFLICT,
    UnknownSpaceError: status.HTTP_422_UNPROCESSABLE_CONTENT,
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
    # Стандартный ответ FastAPI повторяет присланные данные, то есть и код входа.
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
