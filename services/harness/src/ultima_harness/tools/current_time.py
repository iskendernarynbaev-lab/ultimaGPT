from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from ultima_harness.exceptions import ToolError
from ultima_harness.tools.base import Tool


class CurrentTimeInput(BaseModel):
    timezone: str = Field(description="IANA time zone name, e.g. Asia/Bishkek or UTC")


async def get_current_time(tool_input: CurrentTimeInput) -> str:
    try:
        timezone = ZoneInfo(tool_input.timezone)
    except (KeyError, ValueError, OSError) as error:
        raise ToolError(
            f"Expected IANA time zone name, got {tool_input.timezone!r}"
        ) from error
    return datetime.now(timezone).isoformat(timespec="seconds")


CURRENT_TIME = Tool(
    name="get_current_time",
    description=(
        "Get the current date and time in a time zone. "
        "Call it whenever the answer depends on today's date or the current time."
    ),
    input_model=CurrentTimeInput,
    handler=get_current_time,
    needs=frozenset(),
)
