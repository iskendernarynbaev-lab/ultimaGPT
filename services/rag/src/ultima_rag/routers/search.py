from dataclasses import asdict

from fastapi import APIRouter

from ultima_rag.dependencies import CurrentUserIdDep, SearchServiceDep
from ultima_rag.schemas.search import ChunkResponse, SearchRequest, SearchResponse

router = APIRouter(prefix="/search", tags=["search"])


@router.post("")
async def search(
    payload: SearchRequest, user_id: CurrentUserIdDep, service: SearchServiceDep
) -> SearchResponse:
    """Найти куски страниц пользователя, подходящие к вопросу."""
    result = await service.search(user_id, payload.query, payload.limit)
    return SearchResponse(
        documents=result.documents,
        chunks=[ChunkResponse.model_validate(asdict(item)) for item in result.chunks],
    )
