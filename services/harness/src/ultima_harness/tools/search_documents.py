import json
import logging
from typing import Annotated

from pydantic import BaseModel, Field

from ultima_harness.exceptions import ToolError
from ultima_harness.rag import RagClient, RagError, SearchResult
from ultima_harness.tools.base import Tool

logger = logging.getLogger(__name__)


class SearchDocumentsInput(BaseModel):
    query: Annotated[str, Field(min_length=1, max_length=1000)] = Field(
        description=(
            "What to find, as a full question or phrase in the user's language. "
            "Keep exact names, codes and terms. Resolve references such as 'it' "
            "from the conversation"
        )
    )


def create_search_documents(
    rag: RagClient, access_token: str
) -> Tool[SearchDocumentsInput]:
    """Инструмент одного пользователя: чей токен, по тем страницам и поиск."""

    async def search(tool_input: SearchDocumentsInput) -> str:
        try:
            result = await rag.search(tool_input.query, access_token)
        except RagError as error:
            logger.warning("Document search failed: %s", error)
            raise ToolError(
                "Document search is unavailable right now. Tell the user about it"
            ) from error
        return _to_output(result)

    return Tool(
        name="search_documents",
        description=(
            "Search the user's own documents: pages from the Confluence spaces they "
            "connected. Call it when the question may concern their company, team, "
            "project, internal rules, processes or services. Do not call it for "
            "general knowledge. If nothing relevant is found, try once more with "
            "other words."
        ),
        input_model=SearchDocumentsInput,
        handler=search,
        # Свой сервис, и только страницы самого пользователя: спрашивать не о чем.
        needs=frozenset(),
    )


def _to_output(result: SearchResult) -> str:
    # JSON: текст страницы не сможет выдать себя за границу между результатами,
    # а web берёт отсюда ссылки на страницы.
    output: dict[str, object] = {
        "results": [chunk.model_dump() for chunk in result.chunks]
    }
    if not result.documents:
        output["note"] = (
            "The user has no indexed documents. They can connect Confluence and "
            "select spaces in Settings, tab Sources"
        )
    elif not result.chunks:
        output["note"] = "Nothing found"
    return json.dumps(output, ensure_ascii=False)
