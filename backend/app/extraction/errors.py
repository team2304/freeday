"""What a provider can raise, and the plain words shown for a failed job (the UI reuses them)."""

from typing import Literal, get_args

TransientCode = Literal["rate_limited", "provider_error", "timeout"]


class ProviderError(Exception):
    """Base class for the errors a provider is allowed to raise."""


class Transient(ProviderError):
    """Worth retrying later: a per-minute 429 (rate_limited), a 5xx or a lost connection
    (provider_error), or no answer in time (timeout)."""

    def __init__(self, code: TransientCode, detail: str = "") -> None:
        if code not in get_args(TransientCode):
            raise ValueError(f"Unknown transient error code: {code}")
        super().__init__(detail or code)
        self.code = code


class InvalidOutput(ProviderError):
    """The reply was not JSON, or did not fit our schema. Retried once."""


class QuotaExhausted(ProviderError):
    """The provider's daily quota is used up. Retrying today will not help."""


class ProviderConfig(ProviderError):
    """The provider refused the request itself (bad key, bad request, unknown model), or no
    key is set. Retrying cannot help until someone fixes the settings."""


_AFTER = " You can try again, or enter the shipment by hand."
ERROR_MESSAGES = {
    "rate_limited": "The extraction service was busy every time we asked." + _AFTER,
    "provider_error": "The extraction service had a problem every time we asked." + _AFTER,
    "timeout": "The extraction service took too long every time we asked." + _AFTER,
    "invalid_output": "The extraction did not return usable fields." + _AFTER,
    "quota_exhausted": "Today's free extraction quota is used up. Try again tomorrow, "
    "or enter the shipment by hand.",
    "provider_config": "Live extraction is not set up correctly right now. "
    "You can enter the shipment by hand.",
    "too_many_attempts": "The extraction was interrupted too many times." + _AFTER,
    "internal": "Something went wrong on our side." + _AFTER,
}


def error_message(code: str | None) -> str | None:
    if code is None:
        return None
    return ERROR_MESSAGES.get(code, ERROR_MESSAGES["internal"])
