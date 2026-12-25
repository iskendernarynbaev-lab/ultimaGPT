from fastapi import APIRouter, status

from ultima_harness.dependencies import CurrentUserIdDep, KeyServiceDep
from ultima_harness.models import KeyProvider
from ultima_harness.schemas.error import CodedErrorResponse
from ultima_harness.schemas.key import KeyResponse, KeySave

router = APIRouter(prefix="/keys", tags=["keys"])


@router.put(
    "/{provider}",
    responses={status.HTTP_502_BAD_GATEWAY: {"model": CodedErrorResponse}},
)
async def save_key(
    provider: KeyProvider,
    payload: KeySave,
    user_id: CurrentUserIdDep,
    service: KeyServiceDep,
) -> KeyResponse:
    """Проверить ключ у провайдера и сохранить вместо прежнего."""
    last_four = await service.save(user_id, provider, payload.api_key)
    return KeyResponse(provider=provider, last_four=last_four)


@router.delete("/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_key(
    provider: KeyProvider, user_id: CurrentUserIdDep, service: KeyServiceDep
) -> None:
    await service.delete(user_id, provider)
