"""Where extracted fields come from. A provider only reads a PDF and answers; the job in
app.jobs decides what to do with the answer or the error (D55)."""

import copy
import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.config import get_settings
from app.extraction.errors import ProviderConfig, ProviderError

SAMPLES_DIR = Path(__file__).parents[1] / "samples"


@dataclass
class ProviderResult:
    raw: dict  # the reply as a dict, not yet checked against our schema
    model: str


class Provider(Protocol):
    def extract(self, pdf: bytes) -> ProviderResult:
        """Raises only the errors in app.extraction.errors (or a bug)."""
        ...


def _load_samples() -> dict[str, dict]:
    """sha256 of each sample PDF -> its ground truth (bl-N.expected.json)."""
    answers = {}
    for path in SAMPLES_DIR.glob("*.pdf"):
        truth = path.with_name(path.stem + ".expected.json")
        answer = json.loads(truth.read_text(encoding="utf-8"))
        if path.stem == "bl-2":
            # One wrong check digit, so a warning shows in the review screen, and one number
            # as printed, with spaces, as a real model returns it.
            answer["containers"][1]["number"] = answer["containers"][1]["number"][:-1] + "7"
            answer["containers"][2]["number"] = "TGHU 123456 7"
        answers[hashlib.sha256(path.read_bytes()).hexdigest()] = answer
    return answers


_SAMPLE_ANSWERS = _load_samples()
_NOTHING = dict.fromkeys(
    ["bl_number", "carrier", "vessel", "voyage", "pol_code", "pod_code", "containers"]
)


class FakeProvider:
    """For local development and tests (D57): knows the samples, finds nothing in other PDFs.

    `fail_with` is raised on the next `times` calls; `delay_seconds` stands in for a slow model.
    """

    def __init__(
        self, fail_with: ProviderError | None = None, times: int = 0, delay_seconds: float = 0
    ) -> None:
        self.fail_with = fail_with
        self.times = times
        self.delay_seconds = delay_seconds

    def extract(self, pdf: bytes) -> ProviderResult:
        if self.delay_seconds:
            time.sleep(self.delay_seconds)
        if self.times > 0:
            self.times -= 1
            raise self.fail_with
        answer = _SAMPLE_ANSWERS.get(hashlib.sha256(pdf).hexdigest(), _NOTHING)
        return ProviderResult(raw=copy.deepcopy(answer), model="fake")


def extraction_available() -> bool:
    """False when Gemini is chosen but has no key: upload then answers 503 (D57)."""
    settings = get_settings()
    return settings.extraction_provider == "fake" or settings.gemini_api_key is not None


def get_provider() -> Provider:
    settings = get_settings()
    if settings.extraction_provider == "fake":
        return FakeProvider(delay_seconds=settings.fake_provider_delay_seconds)
    if settings.gemini_api_key is None:
        raise ProviderConfig("GEMINI_API_KEY is not set")
    from app.extraction.gemini import GeminiProvider  # imports the SDK, which is slow

    return GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
