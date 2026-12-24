class LanguageModelError(Exception):
    """Сбой провайдера. Текст виден клиенту, подробности остаются в __cause__."""


class ModelAccessError(LanguageModelError):
    def __init__(self) -> None:
        super().__init__("Model access is not configured correctly")


class ModelRateLimitError(LanguageModelError):
    def __init__(self) -> None:
        super().__init__("Model rate limit is reached, try again later")


class ModelRequestError(LanguageModelError):
    def __init__(self) -> None:
        super().__init__("Model rejected the request")


class ModelUnavailableError(LanguageModelError):
    def __init__(self) -> None:
        super().__init__("Model is temporarily unavailable, try again later")
