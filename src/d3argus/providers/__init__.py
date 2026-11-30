"""Provider-independent interface to language models.

Concrete adapters (Anthropic, OpenAI, local models) implement :class:`Provider`. They are the only
code allowed to make network requests, and only through the egress guard.
"""

from d3argus.providers.base import (
    CompletionRequest,
    CompletionResponse,
    Message,
    Provider,
    StopReason,
    Usage,
)
from d3argus.providers.errors import (
    AuthenticationError,
    InvalidRequestError,
    InvalidResponseError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RateLimitError,
    RefusalError,
)

__all__ = [
    "AuthenticationError",
    "CompletionRequest",
    "CompletionResponse",
    "InvalidRequestError",
    "InvalidResponseError",
    "Message",
    "Provider",
    "ProviderError",
    "ProviderTimeoutError",
    "ProviderUnavailableError",
    "RateLimitError",
    "RefusalError",
    "StopReason",
    "Usage",
]
