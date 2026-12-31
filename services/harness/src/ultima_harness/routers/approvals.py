from uuid import UUID

from fastapi import APIRouter, status

from ultima_harness.dependencies import ApprovalsDep, CurrentUserIdDep
from ultima_harness.schemas.approval import ApprovalAnswer
from ultima_harness.schemas.error import CodedErrorResponse

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.post(
    "/{approval_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={status.HTTP_404_NOT_FOUND: {"model": CodedErrorResponse}},
)
async def answer_approval(
    approval_id: UUID,
    payload: ApprovalAnswer,
    user_id: CurrentUserIdDep,
    approvals: ApprovalsDep,
) -> None:
    """Разрешить или отклонить действие, о котором спросил запуск."""
    approvals.answer(user_id, approval_id, allowed=payload.allowed)
