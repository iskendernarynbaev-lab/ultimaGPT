from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ultima_rag.exceptions import InvalidTokenError
from ultima_rag.resources import Resources
from ultima_rag.security.tokens import AccessTokenVerifier
from ultima_rag.services.confluence import ConfluenceService
from ultima_rag.services.search import SearchService

# auto_error=False: ответ об ошибке формируем сами, одинаково для всех случаев.
bearer = HTTPBearer(auto_error=False)


def get_current_user_id(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UUID:
    if credentials is None:
        raise InvalidTokenError
    verifier: AccessTokenVerifier = request.app.state.token_verifier
    return verifier.verify(credentials.credentials)


CurrentUserIdDep = Annotated[UUID, Depends(get_current_user_id)]


def get_resources(request: Request) -> Resources:
    return request.app.state.resources


ResourcesDep = Annotated[Resources, Depends(get_resources)]


def get_confluence_service(resources: ResourcesDep) -> ConfluenceService:
    return resources.create_confluence_service()


ConfluenceServiceDep = Annotated[ConfluenceService, Depends(get_confluence_service)]


def get_search_service(resources: ResourcesDep) -> SearchService:
    return resources.create_search_service()


SearchServiceDep = Annotated[SearchService, Depends(get_search_service)]
