from fastapi import APIRouter

from ultima_harness.dependencies import CatalogDep, CurrentUserIdDep, KeyServiceDep
from ultima_harness.schemas.key import KeyResponse
from ultima_harness.schemas.model import ModelResponse, ModelsResponse

router = APIRouter(prefix="/models", tags=["models"])


@router.get("")
async def list_models(
    user_id: CurrentUserIdDep, catalog: CatalogDep, keys: KeyServiceDep
) -> ModelsResponse:
    """Модели каталога и то, подключён ли к ним ключ пользователя."""
    last_four = await keys.list_last_four(user_id)
    return ModelsResponse(
        default=catalog.default,
        models=[
            ModelResponse(
                id=model.id,
                name=model.name,
                context_window=model.context_window,
                key=None
                if model.key_provider is None
                else KeyResponse(
                    provider=model.key_provider,
                    last_four=last_four.get(model.key_provider),
                ),
            )
            for model in catalog.models
        ],
    )
