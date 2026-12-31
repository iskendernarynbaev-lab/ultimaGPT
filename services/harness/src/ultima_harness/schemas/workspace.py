from typing import Literal

from pydantic import BaseModel


class WorkspaceResponse(BaseModel):
    """off: папка не настроена. admin_only: она есть, но не для этого пользователя."""

    status: Literal["ready", "off", "admin_only"]
