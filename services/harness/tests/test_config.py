import pytest
from pydantic import ValidationError

from ultima_harness.config import DEFAULT_CLAUDE_MODEL, HarnessSettings, Provider


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(HarnessSettings.model_config, "env_file", None)
    monkeypatch.delenv("HARNESS_PROVIDER", raising=False)
    monkeypatch.delenv("HARNESS_MODEL", raising=False)


def test_claude_is_used_by_default() -> None:
    settings = HarnessSettings()

    assert settings.provider is Provider.ANTHROPIC
    assert settings.model == DEFAULT_CLAUDE_MODEL


def test_other_provider_requires_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARNESS_PROVIDER", "openai_compatible")

    with pytest.raises(ValidationError, match="HARNESS_MODEL is required"):
        HarnessSettings()
