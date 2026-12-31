class InvalidTokenError(Exception):
    def __init__(self) -> None:
        super().__init__("Token is missing, invalid or expired")


class ServiceError(Exception):
    """Ошибка сценария. По code клиент выбирает, что показать пользователю."""

    code: str


class ConfluenceDisabledError(ServiceError):
    code = "confluence_disabled"

    def __init__(self) -> None:
        super().__init__("Confluence is not configured on this server")


class ConfluenceRejectedError(ServiceError):
    code = "confluence_rejected"

    def __init__(self) -> None:
        super().__init__("Atlassian did not accept this code, connect again")


class ConfluenceUnavailableError(ServiceError):
    code = "confluence_unavailable"

    def __init__(self) -> None:
        super().__init__("Atlassian is unavailable, try again later")


class SpaceUnavailableError(ServiceError):
    """Раздел удалён, в архиве или больше не виден пользователю."""

    code = "space_unavailable"

    def __init__(self) -> None:
        super().__init__("Space does not exist or is not visible to the user")


class PageUnavailableError(ServiceError):
    code = "page_unavailable"

    def __init__(self) -> None:
        super().__init__("Page does not exist or is not visible to the user")


class EmbeddingsUnavailableError(ServiceError):
    code = "embeddings_unavailable"

    def __init__(self) -> None:
        super().__init__("Embedding model is unavailable, try again later")


class NoSitesError(ServiceError):
    code = "no_confluence_sites"

    def __init__(self) -> None:
        super().__init__("Expected access to a Confluence site, got none")


class ReconnectRequiredError(ServiceError):
    """Подключения нет, доступ отозван или токены больше не прочитать."""

    code = "reconnect_required"

    def __init__(self) -> None:
        super().__init__("Confluence is not connected or access has ended")


class UnknownSpaceError(ServiceError):
    code = "unknown_space"

    def __init__(self) -> None:
        super().__init__("Expected spaces from GET /sources/confluence/spaces")
