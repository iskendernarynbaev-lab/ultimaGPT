class LanguageModelError(Exception):
    """Сбой провайдера. Текст виден клиенту, подробности остаются в __cause__.

    По code клиент выбирает, что показать пользователю.
    """

    code: str


class ModelAccessError(LanguageModelError):
    code = "model_access"

    def __init__(self) -> None:
        super().__init__("Provider did not accept the access key")


class ModelRateLimitError(LanguageModelError):
    code = "model_rate_limit"

    def __init__(self) -> None:
        super().__init__("Model rate limit is reached, try again later")


class ModelBillingError(LanguageModelError):
    code = "model_billing"

    def __init__(self) -> None:
        super().__init__("Provider account has no credits left")


class ModelRequestError(LanguageModelError):
    code = "model_request"

    def __init__(self) -> None:
        super().__init__("Model rejected the request")


class ModelUnavailableError(LanguageModelError):
    code = "model_unavailable"

    def __init__(self) -> None:
        super().__init__("Model is temporarily unavailable, try again later")
