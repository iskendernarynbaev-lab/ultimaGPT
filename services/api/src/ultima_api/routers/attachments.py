from collections.abc import Sequence
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from ultima_api.dependencies import AttachmentServiceDep, CurrentUserIdDep
from ultima_api.repositories.attachment import StoredFile
from ultima_api.schemas.attachment import StoredFileResponse
from ultima_api.schemas.deletion import DeletionRequest, DeletionResponse
from ultima_api.schemas.error import ErrorResponse

router = APIRouter(prefix="/attachments", tags=["attachments"])


@router.get("", response_model=list[StoredFileResponse])
async def list_attachments(
    user_id: CurrentUserIdDep,
    service: AttachmentServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> Sequence[StoredFile]:
    """Файлы из всех диалогов, сначала новые."""
    return await service.list_recent(user_id, limit=limit, offset=offset)


@router.delete("")
async def delete_all_attachments(
    user_id: CurrentUserIdDep, service: AttachmentServiceDep
) -> DeletionResponse:
    return DeletionResponse(deleted=await service.delete(user_id, None))


# POST: у DELETE тело запроса не предусмотрено, прокси может его отбросить.
@router.post("/delete")
async def delete_attachments(
    payload: DeletionRequest, user_id: CurrentUserIdDep, service: AttachmentServiceDep
) -> DeletionResponse:
    return DeletionResponse(deleted=await service.delete(user_id, payload.ids))


@router.get(
    "/{attachment_id}",
    response_class=Response,
    responses={
        status.HTTP_200_OK: {"content": {"application/octet-stream": {}}},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
async def download_attachment(
    attachment_id: UUID, user_id: CurrentUserIdDep, service: AttachmentServiceDep
) -> Response:
    """Скачать файл в том виде, в котором его приложили."""
    attachment, content = await service.read(user_id, attachment_id)
    name = quote(attachment.name, safe="")
    return Response(
        content,
        media_type="application/octet-stream",
        # Только скачивание: открытая страница или SVG могли бы выполнить скрипт.
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{name}",
            "X-Content-Type-Options": "nosniff",
        },
    )
