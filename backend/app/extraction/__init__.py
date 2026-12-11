"""Reading a B/L: the fields we ask for, the checks on them, and the providers (D57, D58)."""

from app.extraction.checks import validate
from app.extraction.errors import (
    ERROR_MESSAGES,
    InvalidOutput,
    ProviderError,
    QuotaExhausted,
    Transient,
    error_message,
)
from app.extraction.providers import FakeProvider, Provider, ProviderResult, get_provider
from app.extraction.schema import ExtractedFields

# Stored with every result, so a change to the prompt can be traced in the data (D58).
PROMPT_VERSION = "bl-v1"

__all__ = [
    "ERROR_MESSAGES",
    "PROMPT_VERSION",
    "ExtractedFields",
    "FakeProvider",
    "InvalidOutput",
    "Provider",
    "ProviderError",
    "ProviderResult",
    "QuotaExhausted",
    "Transient",
    "error_message",
    "get_provider",
    "validate",
]
