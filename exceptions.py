class MissingEnvironmentVariableError(Exception):
    """Отсутствует необходимый токен."""


class UnexpectedStatusCodeError(Exception):
    """Api вернул неожиданный код ответа."""
