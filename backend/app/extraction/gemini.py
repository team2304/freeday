"""Gemini through the official google-genai SDK (D14, D57), with the Interactions API
(`client.interactions.create`), which the installed SDK (3.9) documents as the current interface;
`models.generate_content` is described there as legacy.

The SDK is imported only when a real client is built: it takes many seconds to import, and only
the worker needs it.

Error shapes relied on below, read from the installed SDK source, unverified until 3.3b:
- HTTP errors are `google.genai._interactions.APIStatusError` subclasses with `status_code` and
  `body` (the parsed JSON error, `{"error": {"code", "status", "message", "details"}}`).
- A daily quota 429 names it in `details[].violations[].quotaId`, for example
  "GenerateRequestsPerDayPerProjectPerModel-FreeTier"; a per-minute one says "PerMinute".
- A client-side timeout is `APITimeoutError`, a network failure `APIConnectionError` (its parent).
- A reply the SDK cannot read is `APIResponseValidationError`.
- A finished call has `status == "completed"` and the JSON text in `output_text`.
"""

import base64
import json
import logging
from collections.abc import Callable
from typing import Any

from pydantic import SecretStr, ValidationError

from app.extraction.errors import InvalidOutput, ProviderConfig, QuotaExhausted, Transient
from app.extraction.prompt import RESPONSE_SCHEMA, SYSTEM_PROMPT, USER_PROMPT
from app.extraction.providers import ProviderResult
from app.extraction.schema import ExtractedFields

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 60


def http_options():
    """60 s per request, and no retries of the SDK's own: Celery owns retries (D55)."""
    from google.genai import types

    return types.HttpOptions(
        timeout=TIMEOUT_SECONDS * 1000,  # milliseconds
        retry_options=types.HttpRetryOptions(attempts=1),  # 1 attempt = no retry
    )


def _sdk_create(api_key: SecretStr) -> Callable[..., Any]:
    """`client.interactions.create` of a real client, built on first use."""
    client = None

    def create(**request: Any) -> Any:
        nonlocal client
        if client is None:
            from google import genai

            client = genai.Client(api_key=api_key.get_secret_value(), http_options=http_options())
        return client.interactions.create(**request)

    return create


class GeminiProvider:
    def __init__(self, api_key: str, model: str, create: Callable[..., Any] | None = None):
        self.model = model
        # `create` is the boundary tests stub; by default the real SDK call.
        self._create = create or _sdk_create(SecretStr(api_key))

    def __repr__(self) -> str:
        return f"GeminiProvider(model={self.model!r})"

    def extract(self, pdf: bytes) -> ProviderResult:
        request = {
            "model": self.model,
            "system_instruction": SYSTEM_PROMPT,
            "input": [
                {"type": "text", "text": USER_PROMPT},
                {
                    "type": "document",
                    "data": base64.b64encode(pdf).decode("ascii"),
                    "mime_type": "application/pdf",
                },
            ],
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": RESPONSE_SCHEMA,
            },
            "generation_config": {"temperature": 0},
            "store": False,  # nothing is kept on Google's side after the call
            "automatic_continuation": False,  # one request; a cut-off reply is invalid output
            "timeout": TIMEOUT_SECONDS,
        }
        try:
            interaction = self._create(**request)
        except Exception as error:
            raise self._translate(error) from None
        return ProviderResult(raw=self._parse(interaction), model=self.model)

    @staticmethod
    def _parse(interaction: Any) -> dict:
        if getattr(interaction, "status", None) != "completed":
            raise InvalidOutput(f"Interaction ended as {getattr(interaction, 'status', None)}")
        try:
            reply = json.loads(interaction.output_text or "")
            # Our own model: lengths, counts and types, which the API does not enforce.
            return ExtractedFields.model_validate(reply).model_dump()
        except (ValueError, TypeError, ValidationError):  # JSONDecodeError is a ValueError
            raise InvalidOutput("The reply was not JSON in our schema.") from None

    @staticmethod
    def _translate(error: Exception) -> Exception:
        """The SDK's errors to ours (D55). Never logs the key or the request."""
        from google.genai import _interactions as sdk

        if isinstance(error, sdk.APITimeoutError):
            return Transient("timeout")
        if isinstance(error, sdk.APIConnectionError):
            return Transient("provider_error")
        if isinstance(error, sdk.APIResponseValidationError):
            return InvalidOutput("The SDK could not read the reply.")
        if isinstance(error, sdk.APIStatusError):
            code = error.status_code
            if code == 429:
                if "PerDay" in json.dumps(error.body, default=str):
                    return QuotaExhausted()
                return Transient("rate_limited")
            if code == 408:
                return Transient("timeout")
            if code >= 500:
                return Transient("provider_error")
            # 400 bad request, 401/403 bad key, 404 unknown model: retrying cannot help.
            # Only the status is logged: a message could echo part of the request.
            log.error("Gemini refused the request with HTTP %s; check the key and model", code)
            return ProviderConfig()
        if isinstance(error, sdk.APIError):
            return Transient("provider_error")
        if isinstance(error, TimeoutError):
            return Transient("timeout")
        return error  # a bug of ours: the job fails as internal with its traceback
