import asyncio
from datetime import datetime, timedelta

from ultima_harness.llm.base import ToolCall
from ultima_harness.tools.base import ToolRegistry
from ultima_harness.tools.current_time import CURRENT_TIME


def test_returns_time_in_requested_zone() -> None:
    registry = ToolRegistry([CURRENT_TIME])

    result = asyncio.run(
        registry.call(ToolCall("call_1", "get_current_time", {"timezone": "UTC"}))
    )

    assert not result.is_error
    assert datetime.fromisoformat(result.output).utcoffset() == timedelta(0)


def test_unknown_zone_is_reported() -> None:
    registry = ToolRegistry([CURRENT_TIME])

    result = asyncio.run(
        registry.call(ToolCall("call_1", "get_current_time", {"timezone": "../etc"}))
    )

    assert result.is_error
    assert "Expected IANA time zone name" in result.output
