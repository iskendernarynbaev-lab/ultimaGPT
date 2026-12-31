from fastapi import APIRouter, Request

from ultima_harness.dependencies import CurrentUserDep
from ultima_harness.schemas.workspace import WorkspaceResponse

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("")
async def get_workspace(request: Request, user: CurrentUserDep) -> WorkspaceResponse:
    """Могут ли агенты этого пользователя работать с файлами проекта."""
    if request.app.state.workspace is None:
        return WorkspaceResponse(status="off")
    return WorkspaceResponse(status="ready" if user.is_admin else "admin_only")
