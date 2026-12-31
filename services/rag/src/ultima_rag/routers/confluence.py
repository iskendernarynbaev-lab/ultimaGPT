from fastapi import APIRouter, status

from ultima_rag.confluence import Site
from ultima_rag.dependencies import ConfluenceServiceDep, CurrentUserIdDep
from ultima_rag.schemas.confluence import (
    ConfluenceResponse,
    ConnectRequest,
    SiteResponse,
    SpaceResponse,
    SpaceSelection,
    SpaceSyncResponse,
)
from ultima_rag.schemas.error import CodedErrorResponse

router = APIRouter(
    prefix="/sources/confluence",
    tags=["confluence"],
    responses={
        status.HTTP_409_CONFLICT: {"model": CodedErrorResponse},
        status.HTTP_502_BAD_GATEWAY: {"model": CodedErrorResponse},
    },
)


@router.get("")
async def get_confluence(
    user_id: CurrentUserIdDep, service: ConfluenceServiceDep
) -> ConfluenceResponse:
    return _to_response(service.client_id, await service.list_sites(user_id))


@router.put("", responses={status.HTTP_400_BAD_REQUEST: {"model": CodedErrorResponse}})
async def connect_confluence(
    payload: ConnectRequest, user_id: CurrentUserIdDep, service: ConfluenceServiceDep
) -> ConfluenceResponse:
    """Подключить по коду, с которым вернул Atlassian. Прежний доступ заменяется."""
    sites = await service.connect(
        user_id,
        code=payload.code.get_secret_value(),
        redirect_uri=payload.redirect_uri,
    )
    return _to_response(service.client_id, sites)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_confluence(
    user_id: CurrentUserIdDep, service: ConfluenceServiceDep
) -> None:
    await service.disconnect(user_id)


@router.get("/spaces")
async def list_spaces(
    user_id: CurrentUserIdDep, service: ConfluenceServiceDep
) -> list[SpaceResponse]:
    """Разделы, которые пользователь видит в Confluence прямо сейчас."""
    return [
        SpaceResponse(
            site_id=choice.space.site_id,
            id=choice.space.id,
            key=choice.space.key,
            name=choice.space.name,
            personal=choice.space.type == "personal",
            url=choice.space.url,
            selected=choice.selected,
        )
        for choice in await service.list_spaces(user_id)
    ]


@router.put("/spaces", status_code=status.HTTP_204_NO_CONTENT)
async def select_spaces(
    payload: SpaceSelection, user_id: CurrentUserIdDep, service: ConfluenceServiceDep
) -> None:
    """Заменить список выбранных разделов."""
    await service.select_spaces(
        user_id, [(space.site_id, space.id) for space in payload.spaces]
    )


@router.get("/sync")
async def list_sync_states(
    user_id: CurrentUserIdDep, service: ConfluenceServiceDep
) -> list[SpaceSyncResponse]:
    """Как идёт загрузка выбранных разделов. Atlassian не спрашивает."""
    return [
        SpaceSyncResponse(
            site_id=state.site_id,
            id=state.space_id,
            pages=state.pages,
            pending=state.pending,
            synced_at=state.synced_at,
            error=state.error,
        )
        for state in await service.list_sync_states(user_id)
    ]


@router.post("/sync", status_code=status.HTTP_202_ACCEPTED)
async def request_sync(
    user_id: CurrentUserIdDep, service: ConfluenceServiceDep
) -> None:
    """Перечитать разделы сейчас. Загрузку выполняет отдельный процесс."""
    await service.request_sync(user_id)


def _to_response(client_id: str | None, sites: list[Site] | None) -> ConfluenceResponse:
    return ConfluenceResponse(
        client_id=client_id,
        sites=None
        if sites is None
        else [SiteResponse(**site.model_dump()) for site in sites],
    )
