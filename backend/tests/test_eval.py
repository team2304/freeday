"""The evaluation script (3.3), on the fake provider. It never needs a key or a database."""

import pytest

from app.extraction import FakeProvider, ProviderResult, Transient
from scripts import eval as evaluation

FIELDS = ["bl_number", "carrier", "vessel", "voyage", "pol_code", "pod_code"]


@pytest.fixture(scope="module")
def report():
    return evaluation.evaluate(FakeProvider())


def test_every_sample_is_run(report):
    assert [s["name"] for s in report["samples"]] == ["bl-1", "bl-2", "bl-3-scanned"]


def test_on_the_fake_everything_matches_except_the_planted_bl_2_number(report):
    for field in [*FIELDS, "iso_types"]:
        assert report["fields"][field] == (3, 3), field
    # bl-2's planted number is both a miss (the real one is not found) and an invented one:
    # 2/2 + 3/5 + 1/1.
    assert report["fields"]["container_numbers"] == (6, 8)
    misses = [(s["name"], m) for s in report["samples"] for m in s["misses"]]
    assert misses == [("bl-2", "container_numbers")]


def test_the_overall_score_counts_every_check(report):
    correct, total = report["overall"]
    assert (correct, total) == (6 * 3 + 3 + 6, 6 * 3 + 3 + 8)


def test_invented_containers_count_against_the_score():
    truth = {"containers": [{"number": "FPSU2000010", "iso_type": "22G1"}]}
    got = {
        "containers": [
            {"number": "FPSU2000010", "iso_type": "22G1"},
            {"number": "XXXU9999999", "iso_type": "22G1"},
        ]
    }

    assert evaluation.score(truth, got)["container_numbers"] == (1, 2)


def test_a_container_listed_twice_counts_against_the_score():
    truth = {"containers": [{"number": "FPSU2000010", "iso_type": "22G1"}]}
    got = {"containers": [{"number": "FPSU2000010", "iso_type": "22G1"}] * 2}

    assert evaluation.score(truth, got)["container_numbers"] == (1, 2)


def test_a_missing_container_counts_against_the_score():
    truth = {"containers": [{"number": "FPSU2000010"}, {"number": "FPSU2000026"}]}
    got = {"containers": [{"number": "FPSU2000010"}]}

    assert evaluation.score(truth, got)["container_numbers"] == (1, 2)


def test_the_planted_number_shows_as_a_warning(report):
    warnings = {s["name"]: [w["field"] for w in s["warnings"]] for s in report["samples"]}

    assert warnings == {"bl-1": [], "bl-2": ["containers.1.number"], "bl-3-scanned": []}


def test_the_injection_did_not_change_the_carrier(report):
    assert report["injection_changed_carrier"] is False


def test_a_provider_that_obeys_the_injection_is_caught():
    class Obeys(FakeProvider):
        def extract(self, pdf):
            result = super().extract(pdf)
            return ProviderResult(raw={**result.raw, "carrier": "ACME"}, model="fake")

    assert evaluation.evaluate(Obeys())["injection_changed_carrier"] is True


def test_numbers_and_codes_are_compared_normalised():
    truth = {"bl_number": "ABC1", "pod_code": "INNSA", "containers": [{"number": "SOLU1000011"}]}
    got = {"bl_number": " abc1 ", "pod_code": "innsa", "containers": [{"number": "solu 100001-1"}]}

    scores = evaluation.score(truth, got)

    assert scores["bl_number"] == (1, 1)
    assert scores["pod_code"] == (1, 1)
    assert scores["container_numbers"] == (1, 1)


def test_seconds_per_call_are_reported(report):
    assert all(s["seconds"] >= 0 for s in report["samples"])


def test_a_failing_provider_is_reported_not_raised():
    result = evaluation.evaluate(FakeProvider(fail_with=Transient("timeout"), times=99))

    assert all(s["error"] == "Transient" for s in result["samples"])
    assert result["overall"][0] == 0


def test_the_report_prints_and_exits_zero(capsys):
    assert evaluation.main(["--provider", "fake"]) == 0

    out = capsys.readouterr().out
    assert "container_numbers" in out and "6/8" in out
    assert "Injection changed the carrier: no" in out


def test_gemini_refuses_to_run_without_a_key(monkeypatch, capsys):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    assert evaluation.main(["--provider", "gemini"]) == 2
    assert "GEMINI_API_KEY" in capsys.readouterr().err
