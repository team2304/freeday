"""The extraction package: fields schema, warnings, fake provider and provider settings (3.2)."""

import json
import time
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError
from pypdf import PdfWriter

from app.config import Settings, get_settings
from app.extraction import (
    PROMPT_VERSION,
    ExtractedFields,
    FakeProvider,
    GeminiProvider,
    InvalidOutput,
    ProviderConfig,
    QuotaExhausted,
    Transient,
    extraction_available,
    get_provider,
    validate,
)

SAMPLES = Path(__file__).parents[1] / "app" / "samples"
KNOWN_PORTS = {"INNSA", "SGSIN", "USLAX", "CNSHA", "NLRTM"}


def sample(name: str) -> bytes:
    return (SAMPLES / f"{name}.pdf").read_bytes()


def expected(name: str) -> dict:
    return json.loads((SAMPLES / f"{name}.expected.json").read_text(encoding="utf-8"))


def blank_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


EMPTY = {
    "bl_number": None,
    "carrier": None,
    "vessel": None,
    "voyage": None,
    "pol_code": None,
    "pod_code": None,
    "containers": None,
}


# --- The fields schema (D58) ---


def test_every_field_may_be_null():
    assert ExtractedFields.model_validate(EMPTY).model_dump() == EMPTY
    assert ExtractedFields.model_validate({}).model_dump() == EMPTY


def test_a_sample_answer_is_accepted_as_is():
    fields = ExtractedFields.model_validate(expected("bl-2"))

    assert fields.model_dump() == expected("bl-2")


@pytest.mark.parametrize(
    "change",
    [
        {"bl_number": "x" * 36},
        {"carrier": "x" * 81},
        {"vessel": "x" * 81},
        {"voyage": "x" * 21},
        {"pol_code": "x" * 11},
        {"pod_code": "x" * 11},
        {"containers": [{"number": "x" * 21, "iso_type": None}]},
        {"containers": [{"number": None, "iso_type": "x" * 11}]},
        {"containers": [{"number": "MSCU6639870", "iso_type": None}] * 21},
        {"carrier": "BAD\u0000NAME"},
        {"vessel": "lone \ud800 surrogate"},
        {"carrier": 5},
        {"containers": "MSCU6639870"},
    ],
)
def test_bad_or_over_long_values_are_rejected(change):
    with pytest.raises(ValidationError):
        ExtractedFields.model_validate({**EMPTY, **change})


def test_unknown_keys_are_dropped():
    fields = ExtractedFields.model_validate({**EMPTY, "free_days": 99})

    assert "free_days" not in fields.model_dump()


def test_the_prompt_version_is_a_short_constant():
    assert PROMPT_VERSION == "bl-v1"


# --- Warnings, never errors (D58) ---


def warnings_for(**fields) -> list[dict]:
    return validate(ExtractedFields.model_validate({**expected("bl-1"), **fields}), KNOWN_PORTS)


@pytest.mark.parametrize("name", ["bl-1", "bl-2", "bl-3-scanned"])
def test_the_samples_ground_truth_has_no_warnings(name):
    assert validate(ExtractedFields.model_validate(expected(name)), KNOWN_PORTS) == []


def test_a_wrong_check_digit_is_a_warning_on_that_container():
    containers = [
        {"number": "SOLU1000011", "iso_type": "22G1"},
        {"number": "SOLU1000028", "iso_type": "45G1"},
    ]

    assert warnings_for(containers=containers) == [
        {
            "field": "containers.1.number",
            "message": "Not a valid ISO 6346 container number: check the letters and digits.",
        }
    ]


def test_numbers_are_normalised_before_the_check():
    containers = [{"number": "solu 100001-1", "iso_type": "22G1"}]

    assert warnings_for(containers=containers) == []


def test_a_missing_number_is_a_warning():
    assert warnings_for(containers=[{"number": None, "iso_type": "22G1"}]) == [
        {"field": "containers.0.number", "message": "Container number missing."}
    ]


def test_a_duplicate_container_is_a_warning_on_the_second():
    containers = [
        {"number": "SOLU1000011", "iso_type": "22G1"},
        {"number": "SOLU 100001 1", "iso_type": "22G1"},
    ]

    assert warnings_for(containers=containers) == [
        {"field": "containers.1.number", "message": "This container is listed twice."}
    ]


@pytest.mark.parametrize("field", ["pol_code", "pod_code"])
@pytest.mark.parametrize("value", ["INNS", "IN-NSA", "12345", "in nsa"])
def test_a_port_code_in_the_wrong_format_is_a_warning(field, value):
    warnings = warnings_for(**{field: value})

    assert {"field": field, "message": "Not a UN/LOCODE (5 characters, like INNSA)."} in warnings


def test_a_discharge_port_not_in_the_list_is_a_warning():
    assert warnings_for(pod_code="ZZABC") == [
        {
            "field": "pod_code",
            "message": "Port not in the list: today's date will be taken in UTC.",
        }
    ]
    # The port of loading does not set any date, so it is only checked for its format.
    assert warnings_for(pol_code="ZZABC") == []


def test_a_lower_case_port_is_fine_once_upper_cased():
    assert warnings_for(pod_code="innsa") == []


@pytest.mark.parametrize("field, label", [("carrier", "Carrier"), ("bl_number", "B/L number")])
def test_a_missing_carrier_or_bl_number_is_a_warning(field, label):
    assert warnings_for(**{field: None}) == [{"field": field, "message": f"{label} missing."}]


def test_no_containers_is_a_warning():
    assert warnings_for(containers=None) == [
        {"field": "containers", "message": "No containers found."}
    ]
    assert warnings_for(containers=[]) == [
        {"field": "containers", "message": "No containers found."}
    ]


# --- The fake provider ---


@pytest.mark.parametrize("name", ["bl-1", "bl-3-scanned"])
def test_the_fake_returns_the_ground_truth_for_a_sample(name):
    result = FakeProvider().extract(sample(name))

    assert result.raw == expected(name)
    assert result.model == "fake"


def test_the_fake_plants_one_wrong_check_digit_in_bl_2():
    raw = FakeProvider().extract(sample("bl-2")).raw

    truth = expected("bl-2")
    assert {k: v for k, v in raw.items() if k != "containers"} == {
        k: v for k, v in truth.items() if k != "containers"
    }
    warnings = validate(ExtractedFields.model_validate(raw), KNOWN_PORTS)
    assert [w["field"] for w in warnings] == ["containers.1.number"]
    # One number comes back as printed, with spaces; normalising makes it match.
    assert "TGHU 123456 7" in [c["number"] for c in raw["containers"]]


def test_the_fake_finds_nothing_in_any_other_pdf():
    assert FakeProvider().extract(blank_pdf()).raw == EMPTY


@pytest.mark.parametrize("error", [Transient("timeout"), InvalidOutput(), QuotaExhausted()])
def test_the_fake_can_fail_a_given_number_of_times(error):
    provider = FakeProvider(fail_with=error, times=2)

    for _ in range(2):
        with pytest.raises(type(error)):
            provider.extract(sample("bl-1"))
    assert provider.extract(sample("bl-1")).raw == expected("bl-1")


def test_the_fake_can_be_slow():
    start = time.monotonic()
    FakeProvider(delay_seconds=0.2).extract(sample("bl-1"))

    assert time.monotonic() - start >= 0.2


def test_a_transient_error_names_its_kind():
    assert Transient("rate_limited").code == "rate_limited"
    with pytest.raises(ValueError):
        Transient("teapot")


# --- Which provider (D57) ---


def test_local_defaults_to_the_fake(monkeypatch):
    monkeypatch.delenv("EXTRACTION_PROVIDER", raising=False)

    assert Settings(_env_file=None, environment="local").extraction_provider == "fake"


def test_elsewhere_defaults_to_gemini(monkeypatch):
    monkeypatch.delenv("EXTRACTION_PROVIDER", raising=False)
    settings = Settings(_env_file=None, environment="production", jwt_secret="x" * 40)

    assert settings.extraction_provider == "gemini"


def test_the_fake_is_refused_outside_local(monkeypatch):
    monkeypatch.setenv("EXTRACTION_PROVIDER", "fake")

    with pytest.raises(ValidationError, match="only allowed"):
        Settings(_env_file=None, environment="production", jwt_secret="x" * 40)


def test_an_unknown_provider_is_refused(monkeypatch):
    monkeypatch.setenv("EXTRACTION_PROVIDER", "openai")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_get_provider_gives_the_fake_with_the_configured_delay(monkeypatch):
    monkeypatch.setattr(get_settings(), "extraction_provider", "fake")
    monkeypatch.setattr(get_settings(), "fake_provider_delay_seconds", 1.5)

    provider = get_provider()

    assert isinstance(provider, FakeProvider)
    assert provider.delay_seconds == 1.5


def test_get_provider_gives_gemini_with_the_key_and_model(monkeypatch):
    monkeypatch.setattr(get_settings(), "extraction_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k" * 39))
    monkeypatch.setattr(get_settings(), "gemini_model", "gemini-test")

    provider = get_provider()

    assert isinstance(provider, GeminiProvider)
    assert provider.model == "gemini-test"


def test_gemini_without_a_key_is_a_configuration_error(monkeypatch):
    monkeypatch.setattr(get_settings(), "extraction_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    assert extraction_available() is False
    with pytest.raises(ProviderConfig):
        get_provider()


def test_extraction_is_available_with_the_fake_or_a_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "extraction_provider", "fake")
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)
    assert extraction_available() is True

    monkeypatch.setattr(get_settings(), "extraction_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k" * 39))
    assert extraction_available() is True


def test_the_gemini_settings_have_safe_defaults(monkeypatch):
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)

    assert settings.gemini_api_key is None
    assert settings.gemini_model == "gemini-3.5-flash-lite"


def test_the_key_is_kept_out_of_the_settings_repr(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key-value-123")

    settings = Settings(_env_file=None)

    assert settings.gemini_api_key.get_secret_value() == "secret-key-value-123"
    assert "secret-key-value-123" not in repr(settings)
