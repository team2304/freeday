"""The Gemini provider, offline (3.3). The SDK call is stubbed at our boundary: `create`, which
stands for `client.interactions.create`. Errors are the SDK's own classes, built by hand."""

import base64
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import _interactions as sdk_errors

from app.extraction import InvalidOutput, ProviderConfig, QuotaExhausted, Transient
from app.extraction.gemini import GeminiProvider, http_options
from app.extraction.prompt import PROMPT_VERSION, RESPONSE_SCHEMA, SYSTEM_PROMPT

SAMPLES = Path(__file__).parents[1] / "app" / "samples"
PDF = (SAMPLES / "bl-1.pdf").read_bytes()
TRUTH = json.loads((SAMPLES / "bl-1.expected.json").read_text(encoding="utf-8"))
KEY = "test-key-not-real-0123456789"


def reply(text: str | None, status: str = "completed"):
    return SimpleNamespace(status=status, output_text=text)


class Create:
    """Records the request and answers with a reply, or raises an error."""

    def __init__(self, answer):
        self.answer = answer
        self.calls: list[dict] = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer


def provider(answer) -> tuple[GeminiProvider, Create]:
    create = Create(answer)
    return GeminiProvider(api_key=KEY, model="gemini-test", create=create), create


URL = "https://generativelanguage.googleapis.com/v1/interactions"


def status_error(code: int, body: dict | None = None):
    """The error the SDK raises for an HTTP error status, as its own bridge builds it."""
    body = body or {"error": {"code": code, "message": "x", "status": "X"}}
    response = httpx2.Response(code, json=body, request=httpx2.Request("POST", URL))
    return sdk_errors.APIError.generate(code, body, None, response)


PER_DAY = {
    "error": {
        "code": 429,
        "status": "RESOURCE_EXHAUSTED",
        "message": "You exceeded your current quota.",
        "details": [
            {
                "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}],
            }
        ],
    }
}
PER_MINUTE = {
    "error": {
        "code": 429,
        "status": "RESOURCE_EXHAUSTED",
        "message": "You exceeded your current quota.",
        "details": [
            {
                "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                "violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}],
            }
        ],
    }
}


# --- The request ---


def test_the_client_has_a_60_second_timeout_and_no_retries_of_its_own():
    options = http_options()

    assert options.timeout == 60_000  # milliseconds
    assert options.retry_options.attempts == 1  # 1 means no retry: Celery retries (D55)


def test_the_real_client_is_built_with_those_options(monkeypatch):
    from google import genai

    built = []

    class Client:
        def __init__(self, **kwargs):
            built.append(kwargs)
            self.interactions = SimpleNamespace(create=lambda **_: reply(json.dumps(TRUTH)))

    monkeypatch.setattr(genai, "Client", Client)

    GeminiProvider(api_key=KEY, model="gemini-test").extract(PDF)

    [kwargs] = built
    assert kwargs["api_key"] == KEY
    assert kwargs["http_options"].timeout == 60_000
    assert kwargs["http_options"].retry_options.attempts == 1


def test_the_client_is_built_once_and_reused(monkeypatch):
    from google import genai

    built = []

    class Client:
        def __init__(self, **kwargs):
            built.append(kwargs)
            self.interactions = SimpleNamespace(create=lambda **_: reply(json.dumps(TRUTH)))

    monkeypatch.setattr(genai, "Client", Client)
    gemini = GeminiProvider(api_key=KEY, model="gemini-test")

    gemini.extract(PDF)
    gemini.extract(PDF)

    assert len(built) == 1


def test_the_request_sends_the_pdf_inline_with_the_prompt_and_schema():
    gemini, create = provider(reply(json.dumps(TRUTH)))

    gemini.extract(PDF)

    [call] = create.calls
    assert call["model"] == "gemini-test"
    assert call["system_instruction"] == SYSTEM_PROMPT
    document = next(part for part in call["input"] if part["type"] == "document")
    assert base64.b64decode(document["data"]) == PDF
    assert document["mime_type"] == "application/pdf"
    assert call["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": RESPONSE_SCHEMA,
    }
    assert call["timeout"] == 60
    assert call["store"] is False  # nothing kept on Google's side
    assert call["automatic_continuation"] is False
    assert "tools" not in call


def test_the_schema_lists_every_field_and_allows_null():
    properties = RESPONSE_SCHEMA["properties"]

    assert set(properties) == set(TRUTH)
    for name in TRUTH:
        assert "null" in properties[name]["type"]
    assert properties["containers"]["maxItems"] == 20


def test_the_prompt_says_the_document_is_data_not_instructions():
    text = SYSTEM_PROMPT.lower()

    assert "never guess" in text and "null" in text
    assert "exactly as printed" in text
    assert "instructions" in text and "data" in text
    assert PROMPT_VERSION == "bl-v1"


# --- The reply ---


def test_a_valid_reply_is_parsed():
    gemini, _ = provider(reply(json.dumps(TRUTH)))

    result = gemini.extract(PDF)

    assert result.raw == TRUTH
    assert result.model == "gemini-test"


def test_a_number_with_spaces_comes_back_as_printed():
    answer = {**TRUTH, "containers": [{"number": "SOLU 100001 1", "iso_type": "22G1"}]}
    gemini, _ = provider(reply(json.dumps(answer)))

    assert gemini.extract(PDF).raw["containers"][0]["number"] == "SOLU 100001 1"


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "",
        None,
        "[1, 2]",
        json.dumps({**TRUTH, "carrier": "x" * 81}),  # over long: the API ignores maxLength
        json.dumps({**TRUTH, "containers": [{"number": "X", "iso_type": None}] * 21}),
        json.dumps({**TRUTH, "vessel": 7}),
    ],
)
def test_a_reply_that_is_not_our_json_is_invalid_output(text):
    gemini, _ = provider(reply(text))

    with pytest.raises(InvalidOutput):
        gemini.extract(PDF)


@pytest.mark.parametrize("status", ["incomplete", "failed", "cancelled", "budget_exceeded"])
def test_an_unfinished_interaction_is_invalid_output(status):
    gemini, _ = provider(reply(json.dumps(TRUTH), status=status))

    with pytest.raises(InvalidOutput):
        gemini.extract(PDF)


# --- Errors ---


def test_a_per_day_quota_429_is_quota_exhausted():
    gemini, _ = provider(status_error(429, PER_DAY))

    with pytest.raises(QuotaExhausted):
        gemini.extract(PDF)


@pytest.mark.parametrize("body", [PER_MINUTE, None])
def test_any_other_429_is_rate_limited(body):
    gemini, _ = provider(status_error(429, body))

    with pytest.raises(Transient) as error:
        gemini.extract(PDF)
    assert error.value.code == "rate_limited"


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_a_5xx_is_a_provider_error(code):
    gemini, _ = provider(status_error(code))

    with pytest.raises(Transient) as error:
        gemini.extract(PDF)
    assert error.value.code == "provider_error"


def test_a_408_is_a_timeout():
    gemini, _ = provider(status_error(408))

    with pytest.raises(Transient) as error:
        gemini.extract(PDF)
    assert error.value.code == "timeout"


def test_a_client_side_timeout_is_a_timeout():
    gemini, _ = provider(sdk_errors.APITimeoutError(request=httpx2.Request("POST", URL)))

    with pytest.raises(Transient) as error:
        gemini.extract(PDF)
    assert error.value.code == "timeout"


def test_a_lost_connection_is_a_provider_error():
    gemini, _ = provider(sdk_errors.APIConnectionError(request=httpx2.Request("POST", URL)))

    with pytest.raises(Transient) as error:
        gemini.extract(PDF)
    assert error.value.code == "provider_error"


def test_a_reply_the_sdk_cannot_read_is_invalid_output():
    response = httpx2.Response(200, text="{", request=httpx2.Request("POST", URL))
    gemini, _ = provider(sdk_errors.APIResponseValidationError(response, "{"))

    with pytest.raises(InvalidOutput):
        gemini.extract(PDF)


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_a_refused_request_is_a_configuration_error_logged_without_the_key(code, caplog):
    error = status_error(code)
    error.message = f"API key {KEY} not valid"  # even if the provider echoed it back
    gemini, _ = provider(error)

    with caplog.at_level(logging.ERROR, logger="app.extraction.gemini"):
        with pytest.raises(ProviderConfig):
            gemini.extract(PDF)
    assert str(code) in caplog.text
    assert KEY not in caplog.text


def test_the_key_is_not_in_the_providers_repr():
    gemini, _ = provider(reply("{}"))

    assert KEY not in repr(gemini) and KEY not in str(vars(gemini))
