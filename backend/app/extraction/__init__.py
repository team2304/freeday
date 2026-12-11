"""Reading a B/L: the fields we ask for, the checks on them, and the providers (D57, D58)."""

from app.extraction.checks import validate
from app.extraction.errors import (
    ERROR_MESSAGES,
    InvalidOutput,
    ProviderConfig,
    ProviderError,
    QuotaExhausted,
    Transient,
    error_message,
)
from app.extraction.gemini import GeminiProvider
from app.extraction.prompt import PROMPT_VERSION
from app.extraction.providers import (
    FakeProvider,
    Provider,
    ProviderResult,
    extraction_available,
    get_provider,
)
from app.extraction.schema import ExtractedFields

__all__ = [
    "ERROR_MESSAGES",
    "PROMPT_VERSION",
    "ExtractedFields",
    "FakeProvider",
    "GeminiProvider",
    "InvalidOutput",
    "Provider",
    "ProviderConfig",
    "ProviderError",
    "ProviderResult",
    "QuotaExhausted",
    "Transient",
    "error_message",
    "extraction_available",
    "get_provider",
    "validate",
]
