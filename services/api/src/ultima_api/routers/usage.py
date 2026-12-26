from fastapi import APIRouter

from ultima_api.dependencies import CurrentUserIdDep, UsageServiceDep
from ultima_api.schemas.usage import UsageResponse
from ultima_api.services.usage import Usage

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=UsageResponse)
async def get_usage(user_id: CurrentUserIdDep, service: UsageServiceDep) -> Usage:
    """Сколько у пользователя диалогов и файлов."""
    return await service.get(user_id)
