from uuid import UUID


class InvalidTokenError(Exception):
    def __init__(self) -> None:
        super().__init__("Token is missing, invalid or expired")


class ToolError(Exception):
    """Ожидаемая ошибка инструмента. Текст увидит модель и сможет исправиться."""


class ServiceError(Exception):
    """Ошибка сценария. По code клиент выбирает, что показать пользователю."""

    code: str


class ApprovalNotFoundError(ServiceError):
    code = "approval_not_found"

    def __init__(self, approval_id: UUID) -> None:
        super().__init__(f"Approval {approval_id} not found or already closed")


class UnknownModelError(ServiceError):
    code = "unknown_model"

    def __init__(self, model_id: str) -> None:
        super().__init__(f"Expected model from GET /models, got {model_id!r}")


class KeyRequiredError(ServiceError):
    code = "key_required"

    def __init__(self, provider: str) -> None:
        super().__init__(f"Model needs your {provider} key")


class StoredKeyUnreadableError(ServiceError):
    """Мастер-ключ заменили. Для пользователя выход тот же: ввести ключ заново."""

    code = "model_access"

    def __init__(self, provider: str) -> None:
        super().__init__(f"Stored {provider} key can not be read, enter it again")


class KeyRejectedError(ServiceError):
    code = "key_rejected"

    def __init__(self, provider: str) -> None:
        super().__init__(f"{provider} did not accept this key")


class ProviderUnavailableError(ServiceError):
    code = "provider_unavailable"

    def __init__(self, provider: str) -> None:
        super().__init__(f"Could not check the key: {provider} is unavailable")
