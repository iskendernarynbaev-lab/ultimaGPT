from uuid import UUID


class NotFoundError(Exception):
    """Запрошенный объект не существует."""


class InvalidTokenError(Exception):
    def __init__(self) -> None:
        super().__init__("Token is missing, invalid or expired")


class StorageUnavailableError(Exception):
    """Хранилище файлов не ответило или отказало. Причина – в __cause__."""

    def __init__(self) -> None:
        super().__init__("File storage is unavailable, try again later")


class ConflictError(Exception):
    """Действие несовместимо с текущим состоянием объекта."""


class ConversationNotFoundError(NotFoundError):
    def __init__(self, conversation_id: UUID) -> None:
        super().__init__(f"Conversation {conversation_id} not found")


class AgentNotFoundError(NotFoundError):
    def __init__(self, agent_id: UUID) -> None:
        super().__init__(f"Agent {agent_id} not found")


class ReplyInProgressError(ConflictError):
    def __init__(self, conversation_id: UUID) -> None:
        super().__init__(f"Conversation {conversation_id} is still being answered")


class AttachmentNotFoundError(NotFoundError):
    def __init__(self, attachment_id: UUID) -> None:
        super().__init__(f"Attachment {attachment_id} not found")


class StoredFileMissingError(NotFoundError):
    """Описание файла в базе есть, а самого файла в хранилище нет."""

    def __init__(self, file_id: UUID) -> None:
        super().__init__(f"Content of attachment {file_id} is lost")
