from uuid import UUID


class ServiceError(Exception):
    """Ожидаемая ошибка сценария. Текст виден клиенту."""


class UserNotFoundError(ServiceError):
    def __init__(self, user_id: UUID) -> None:
        super().__init__(f"User {user_id} not found")


class EmailAlreadyExistsError(ServiceError):
    def __init__(self) -> None:
        super().__init__("User with this email already exists")


class SelfAdminChangeError(ServiceError):
    """Не даёт админу случайно оставить систему без администратора."""

    def __init__(self) -> None:
        super().__init__("Admins cannot deactivate themselves or change their own role")


class InvalidCredentialsError(ServiceError):
    """Одинакова для неверного email и пароля, чтобы не выдать, кто зарегистрирован."""

    def __init__(self) -> None:
        super().__init__("Incorrect email or password")


class IncorrectPasswordError(ServiceError):
    def __init__(self) -> None:
        super().__init__("Current password is incorrect")


class InvalidTokenError(ServiceError):
    def __init__(self) -> None:
        super().__init__("Token is missing, invalid or expired")


class GoogleSignInDisabledError(ServiceError):
    def __init__(self) -> None:
        super().__init__("Google sign-in is not configured")


class GoogleSignInError(ServiceError):
    def __init__(self) -> None:
        super().__init__("Google sign-in is invalid or expired, start again")


class GoogleUnavailableError(ServiceError):
    def __init__(self) -> None:
        super().__init__("Google sign-in is unavailable")


class GoogleLinkRequiredError(ServiceError):
    """Email занят аккаунтом с паролем. Токен позволяет подключить к нему Google."""

    def __init__(self, link_token: str) -> None:
        super().__init__("User with this email already exists, confirm its password")
        self.link_token = link_token


class PermissionDeniedError(ServiceError):
    def __init__(self) -> None:
        super().__init__("Admin role is required")
