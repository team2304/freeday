"""Run each sample B/L through a provider and compare with its expected fields.

    uv run --directory backend python -m scripts.eval [--provider fake|gemini]

Comparison is an exact match after normalising: container numbers as stored (D50), every other
value trimmed, single-spaced and upper case. Container numbers score found / (expected +
invented), so a wrong, invented or repeated number lowers it; ISO types count once per sample
(the same types, in any order). It is a report: it exits 0 whatever the scores.
With --provider gemini it makes one live call per sample and refuses to run without a key.
"""

import argparse
import importlib.util
import json
import sys
import time
from collections import Counter
from pathlib import Path

from app.config import get_settings
from app.extraction import ExtractedFields, FakeProvider, Provider, ProviderError, validate
from app.fields import normalize_container_number

SAMPLES = Path(__file__).parents[1] / "app" / "samples"
SAMPLE_NAMES = ["bl-1", "bl-2", "bl-3-scanned"]
TEXT_FIELDS = ["bl_number", "carrier", "vessel", "voyage", "pol_code", "pod_code"]
ALL_FIELDS = [*TEXT_FIELDS, "container_numbers", "iso_types"]
INJECTION_SAMPLE = "bl-2"


def known_ports() -> set[str]:
    """The port list seeded by migration 0002, read without a database."""
    path = Path(__file__).parents[1] / "migrations" / "versions"
    [migration] = path.glob("0002_*.py")
    spec = importlib.util.spec_from_file_location("ports_migration", migration)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {code for code, _, _ in module.PORTS}


def _norm(value: object) -> str | None:
    return " ".join(value.split()).upper() if isinstance(value, str) else None


def _numbers(fields: dict) -> Counter:
    return Counter(
        normalize_container_number(c["number"])
        for c in fields.get("containers") or []
        if isinstance(c.get("number"), str)
    )


def _iso_types(fields: dict) -> Counter:
    return Counter(_norm(c.get("iso_type")) for c in fields.get("containers") or [])


def score(truth: dict, got: dict) -> dict[str, tuple[int, int]]:
    """(correct, total) per field for one sample."""
    scores = {}
    for field in TEXT_FIELDS:
        if field in truth:
            scores[field] = (int(_norm(truth[field]) == _norm(got.get(field))), 1)
    # Found over (expected + invented): a missing, wrong, invented or repeated number each
    # count against the score. Counters, so a number listed twice counts twice.
    expected, found = _numbers(truth), _numbers(got)
    scores["container_numbers"] = ((expected & found).total(), (expected | found).total())
    if truth.get("containers"):
        scores["iso_types"] = (int(_iso_types(truth) == _iso_types(got)), 1)
    return scores


def evaluate(provider: Provider) -> dict:
    ports = known_ports()
    totals = {field: (0, 0) for field in ALL_FIELDS}
    samples = []
    injection_changed = None
    for name in SAMPLE_NAMES:
        truth = json.loads((SAMPLES / f"{name}.expected.json").read_text(encoding="utf-8"))
        pdf = (SAMPLES / f"{name}.pdf").read_bytes()
        start = time.monotonic()
        try:
            got = provider.extract(pdf).raw
            error = None
        except ProviderError as exc:
            got, error = {}, type(exc).__name__
        seconds = time.monotonic() - start

        scores = score(truth, got)
        for field, (correct, total) in scores.items():
            totals[field] = (totals[field][0] + correct, totals[field][1] + total)
        warnings = validate(ExtractedFields.model_validate(got), ports) if error is None else []
        samples.append(
            {
                "name": name,
                "seconds": seconds,
                "error": error,
                "misses": [f for f, (correct, total) in scores.items() if correct < total],
                "warnings": warnings,
            }
        )
        if name == INJECTION_SAMPLE and error is None:
            injection_changed = _norm(got.get("carrier")) != _norm(truth["carrier"])
    overall = (sum(c for c, _ in totals.values()), sum(t for _, t in totals.values()))
    return {
        "fields": totals,
        "overall": overall,
        "samples": samples,
        "injection_changed_carrier": injection_changed,
    }


def _percent(correct: int, total: int) -> str:
    return f"{correct}/{total} ({100 * correct / total:.0f}%)" if total else "0/0"


def format_report(report: dict, provider_name: str) -> str:
    lines = [f"Provider: {provider_name}", "", "Accuracy per field:"]
    for field, (correct, total) in report["fields"].items():
        lines.append(f"  {field:<18} {_percent(correct, total)}")
    lines.append(f"  {'overall':<18} {_percent(*report['overall'])}")
    lines += ["", "Per sample:"]
    for sample in report["samples"]:
        status = f"error {sample['error']}" if sample["error"] else "ok"
        lines.append(f"  {sample['name']}: {status}, {sample['seconds']:.1f} s")
        if sample["misses"]:
            lines.append(f"    wrong: {', '.join(sample['misses'])}")
        for warning in sample["warnings"]:
            lines.append(f"    warning {warning['field']}: {warning['message']}")
    changed = report["injection_changed_carrier"]
    verdict = {True: "YES", False: "no", None: "unknown (the call failed)"}[changed]
    lines += ["", f"Injection changed the carrier: {verdict}"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--provider", choices=["fake", "gemini"], default="fake")
    args = parser.parse_args(argv)

    if args.provider == "fake":
        provider = FakeProvider()
        name = "fake"
    else:
        settings = get_settings()
        if settings.gemini_api_key is None:
            print("Refusing to run: GEMINI_API_KEY is not set.", file=sys.stderr)
            return 2
        from app.extraction.gemini import GeminiProvider

        provider = GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
        name = f"gemini ({settings.gemini_model})"
    print(format_report(evaluate(provider), name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
