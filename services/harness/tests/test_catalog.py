import re

import pytest
from pydantic import ValidationError

from ultima_harness.exceptions import UnknownModelError
from ultima_harness.llm.catalog import ModelCatalog, load_catalog

LOCAL = {
    "id": "local",
    "name": "Local",
    "provider": "openai_compatible",
    "model": "qwen",
    "context_window": 1000,
}


def test_shipped_catalog_is_valid() -> None:
    catalog = load_catalog()

    assert catalog.get(catalog.default).id == catalog.default


def test_unknown_model_is_reported() -> None:
    with pytest.raises(UnknownModelError, match="'missing'"):
        load_catalog().get("missing")


@pytest.mark.parametrize(
    ("catalog", "message"),
    [
        ({"default": "local", "models": [LOCAL, LOCAL]}, "unique model ids"),
        ({"default": "other", "models": [LOCAL]}, "Expected default from"),
        # effort есть только у Claude: молча пропускать его нельзя.
        ({"default": "local", "models": [{**LOCAL, "effort": "low"}]}, "effort"),
    ],
    ids=["duplicate", "default", "foreign-parameter"],
)
def test_mistake_in_catalog_is_rejected(catalog: object, message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        ModelCatalog.model_validate(catalog)
