from uuid import UUID


class NotFoundError(Exception):
    """Запрошенный объект не существует."""


class InvalidTokenError(Exception):
    def __init__(self) -> None:
        super().__init__("Token is missing, invalid or expired")


class ConflictError(Exception):
    """Действие несовместимо с текущим состоянием объекта."""


class ConversationNotFoundError(NotFoundError):
    def __init__(self, conversation_id: UUID) -> None:
        super().__init__(f"Conversation {conversation_id} not found")


class ReplyInProgressError(ConflictError):
    def __init__(self, conversation_id: UUID) -> None:
        super().__init__(f"Conversation {conversation_id} is still being answered")
