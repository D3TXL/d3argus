"""Normalized provider errors. Adapters translate every vendor-specific failure into these."""


class ProviderError(Exception):
    retryable: bool = False

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider


class AuthenticationError(ProviderError):
    """Missing, invalid or revoked credentials."""


class InvalidRequestError(ProviderError):
    """The request was rejected as malformed or unsupported (e.g. unknown model)."""


class InvalidResponseError(ProviderError):
    """The response could not be parsed or did not match the requested structure."""


class RefusalError(ProviderError):
    """The model declined the request. Recorded as an outcome; never worked around."""


class RateLimitError(ProviderError):
    retryable = True

    def __init__(self, provider: str, message: str, retry_after_s: float | None = None) -> None:
        super().__init__(provider, message)
        self.retry_after_s = retry_after_s


class ProviderTimeoutError(ProviderError):
    retryable = True


class ProviderUnavailableError(ProviderError):
    """Server-side failure (5xx, overloaded)."""

    retryable = True
