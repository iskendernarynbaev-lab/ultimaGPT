class InvalidTokenError(Exception):
    def __init__(self) -> None:
        super().__init__("Token is missing, invalid or expired")


class ToolError(Exception):
    """Ожидаемая ошибка инструмента. Текст увидит модель и сможет исправиться."""
