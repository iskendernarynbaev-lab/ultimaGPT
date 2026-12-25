from fastapi import APIRouter, Response, status

from ultima_auth.dependencies import AuthServiceDep, UserServiceDep
from ultima_auth.models import Role, User
from ultima_auth.schemas.auth import LoginRequest, RefreshTokenRequest, TokenResponse
from ultima_auth.schemas.error import ErrorResponse
from ultima_auth.schemas.user import RegisterRequest, UserResponse
from ultima_auth.services.auth import TokenPair

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
    responses={status.HTTP_409_CONFLICT: {"model": ErrorResponse}},
)
async def register(payload: RegisterRequest, service: UserServiceDep) -> User:
    return await service.create(
        payload.email, payload.password.get_secret_value(), Role.USER
    )


@router.post(
    "/login", responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}}
)
async def login(
    payload: LoginRequest, service: AuthServiceDep, response: Response
) -> TokenResponse:
    tokens = await service.login(payload.email, payload.password.get_secret_value())
    return to_token_response(tokens, response)


@router.post(
    "/refresh", responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}}
)
async def refresh(
    payload: RefreshTokenRequest, service: AuthServiceDep, response: Response
) -> TokenResponse:
    return to_token_response(await service.refresh(payload.refresh_token), response)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(payload: RefreshTokenRequest, service: AuthServiceDep) -> None:
    await service.logout(payload.refresh_token)


def to_token_response(tokens: TokenPair, response: Response) -> TokenResponse:
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=int(tokens.expires_in.total_seconds()),
    )
