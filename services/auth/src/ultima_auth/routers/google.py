from fastapi import APIRouter, Response, status

from ultima_auth.dependencies import (
    GoogleAuthServiceDep,
    GoogleClientDep,
    ResourcesDep,
)
from ultima_auth.routers.auth import to_token_response
from ultima_auth.schemas.auth import (
    GoogleConfigResponse,
    GoogleLinkRequest,
    GoogleLoginRequest,
    TokenResponse,
)
from ultima_auth.schemas.error import ErrorResponse, GoogleLinkRequiredResponse

router = APIRouter(
    prefix="/auth/google",
    tags=["auth"],
    responses={status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse}},
)


@router.get("")
async def get_google_config(resources: ResourcesDep) -> GoogleConfigResponse:
    """Идентификатор приложения Google. Он не секретный и виден в адресе входа."""
    google = resources.google
    return GoogleConfigResponse(client_id=google.client_id if google else None)


@router.post(
    "",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": GoogleLinkRequiredResponse},
        status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse},
    },
)
async def login_with_google(
    payload: GoogleLoginRequest,
    google: GoogleClientDep,
    service: GoogleAuthServiceDep,
    response: Response,
) -> TokenResponse:
    tokens = await service.login(
        google,
        code=payload.code,
        code_verifier=payload.code_verifier,
        redirect_uri=payload.redirect_uri,
    )
    return to_token_response(tokens, response)


@router.post(
    "/link", responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}}
)
async def link_google(
    payload: GoogleLinkRequest, service: GoogleAuthServiceDep, response: Response
) -> TokenResponse:
    """Подключить Google к аккаунту с тем же email и войти."""
    tokens = await service.link(payload.link_token, payload.password.get_secret_value())
    return to_token_response(tokens, response)
