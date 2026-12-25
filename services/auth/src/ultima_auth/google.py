"""Обмен кода входа Google на данные пользователя (OAuth 2.0 + OpenID Connect)."""

import logging
from dataclasses import dataclass

import httpx
import jwt
from pydantic import BaseModel, ValidationError

from ultima_auth.exceptions import GoogleSignInError, GoogleUnavailableError
from ultima_auth.schemas.user import Email

TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - адрес, не секрет
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]
CLOCK_SKEW_SECONDS = 60

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GoogleIdentity:
    # Постоянный номер аккаунта. Email в Google можно сменить, номер – нет.
    subject: str
    email: str


class _TokenResponse(BaseModel):
    id_token: str


class _TokenError(BaseModel):
    error: str


class _Claims(BaseModel):
    sub: str
    email: Email
    email_verified: bool


class GoogleClient:
    def __init__(
        self, http: httpx.AsyncClient, *, client_id: str, client_secret: str
    ) -> None:
        self._http = http
        self.client_id = client_id
        self._client_secret = client_secret

    async def exchange(
        self, *, code: str, code_verifier: str, redirect_uri: str
    ) -> GoogleIdentity:
        """Обменять одноразовый код. redirect_uri сверяет со своим списком Google."""
        try:
            response = await self._http.post(
                TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "client_id": self.client_id,
                    "client_secret": self._client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": redirect_uri,
                },
            )
        except httpx.HTTPError as error:
            logger.warning("Google is unreachable: %s", type(error).__name__)
            raise GoogleUnavailableError from error

        if not response.is_success:
            reason = _read_error(response)
            logger.warning("Google returned %s: %s", response.status_code, reason)
            if reason == "invalid_grant":
                raise GoogleSignInError
            raise GoogleUnavailableError
        try:
            token = _TokenResponse.model_validate_json(response.content)
        except ValidationError as error:
            raise GoogleUnavailableError from error
        return self._read_identity(token.id_token)

    def _read_identity(self, id_token: str) -> GoogleIdentity:
        try:
            claims = _Claims.model_validate(
                jwt.decode(
                    id_token,
                    audience=self.client_id,
                    issuer=ISSUERS,
                    leeway=CLOCK_SKEW_SECONDS,
                    options={
                        # Токен получен от Google напрямую по TLS, поэтому стандарт
                        # разрешает не проверять подпись (OpenID Core, 3.1.3.7).
                        "verify_signature": False,
                        "verify_aud": True,
                        "verify_iss": True,
                        "verify_exp": True,
                        "require": ["aud", "iss", "exp", "sub"],
                    },
                )
            )
        except (jwt.InvalidTokenError, ValidationError) as error:
            logger.warning("Google ID token rejected: %s", type(error).__name__)
            raise GoogleSignInError from error
        if not claims.email_verified:
            raise GoogleSignInError
        return GoogleIdentity(subject=claims.sub, email=claims.email)


def _read_error(response: httpx.Response) -> str:
    try:
        return _TokenError.model_validate_json(response.content).error
    except ValidationError:
        return "unexpected response"
