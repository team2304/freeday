"""The extraction job pipeline (D55, D56): claim, fence, retries, requeue. No Redis needed."""

import hashlib
import logging
import weakref
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path

import pytest
from kombu.exceptions import OperationalError
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app import jobs
from app.extraction import (
    PROMPT_VERSION,
    FakeProvider,
    InvalidOutput,
    ProviderConfig,
    ProviderResult,
    QuotaExhausted,
    Transient,
)
from app.models import Document, Extraction, ExtractionJob, User

SAMPLES = Path(__file__).parents[1] / "app" / "samples"


class Queue:
    """Stands in for Celery: records what would be sent, with its delay."""

    def __init__(self):
        self.sent: list[tuple[int, float]] = []

    def __call__(self, job_id: int, countdown: float = 0) -> None:
        self.sent.append((job_id, countdown))


@pytest.fixture
def queue():
    return Queue()


@pytest.fixture
def run(db_session, queue):
    """Deliver a job to the task once, as the worker would."""

    def deliver(job_id: int, provider) -> None:
        jobs.run_job(
            job_id,
            provider=provider,
            sessions=lambda: nullcontext(db_session),
            enqueue_job=queue,
        )

    return deliver


def make_job(db_session: Session, sample: str = "bl-1", email: str = "ops@example.com"):
    user = db_session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, password_hash="unused", can_extract=True)
        db_session.add(user)
        db_session.flush()
    content = (SAMPLES / f"{sample}.pdf").read_bytes()
    job = ExtractionJob(status="queued")
    db_session.add(
        Document(
            owner_id=user.id,
            filename=f"{sample}.pdf",
            content=content,
            sha256=hashlib.sha256(content).hexdigest(),
            size=len(content),
            pages=1,
            jobs=[job],
        )
    )
    db_session.commit()
    return job.id


def state(db_session: Session, job_id: int) -> tuple:
    db_session.expire_all()
    job = db_session.get(ExtractionJob, job_id)
    return job.status, job.attempts, job.error_code


def extractions(db_session: Session) -> list[Extraction]:
    db_session.expire_all()
    return db_session.scalars(select(Extraction)).all()


# --- The happy path ---


def test_a_job_ends_in_review_with_its_result(db_session, run, queue):
    job_id = make_job(db_session, "bl-2")

    run(job_id, FakeProvider())

    assert state(db_session, job_id) == ("needs_review", 1, None)
    [result] = extractions(db_session)
    assert (result.job_id, result.model, result.prompt_version) == (job_id, "fake", PROMPT_VERSION)
    assert result.raw["carrier"] == "FICTIONAL PACIFIC SHIPPING"
    assert result.warnings == [
        {
            "field": "containers.1.number",
            "message": "Not a valid ISO 6346 container number: check the letters and digits.",
        }
    ]
    assert result.confirmed_at is None
    job = db_session.get(ExtractionJob, job_id)
    assert job.finished_at is not None and job.claimed_at is not None
    assert queue.sent == []


def test_the_provider_is_called_outside_any_transaction(db_session, run):
    job_id = make_job(db_session)
    seen = []

    class Watching(FakeProvider):
        def extract(self, pdf):
            seen.append(db_session.in_transaction())
            return super().extract(pdf)

    run(job_id, Watching())

    assert seen == [False]


# --- Duplicate delivery and crashes ---


def test_the_same_delivery_twice_does_the_work_once(db_session, run):
    job_id = make_job(db_session)
    provider = FakeProvider()
    calls = []
    original = provider.extract
    provider.extract = lambda pdf: calls.append(1) or original(pdf)

    run(job_id, provider)
    run(job_id, provider)

    assert len(calls) == 1
    assert len(extractions(db_session)) == 1
    assert state(db_session, job_id) == ("needs_review", 1, None)


@pytest.mark.parametrize("status", ["needs_review", "confirmed", "failed"])
def test_a_finished_job_is_left_alone(db_session, run, status):
    job_id = make_job(db_session)
    db_session.execute(update(ExtractionJob).values(status=status, attempts=1))
    db_session.commit()

    run(job_id, FakeProvider())

    assert state(db_session, job_id) == (status, 1, None)
    assert extractions(db_session) == []


def test_a_job_being_worked_on_is_not_taken_twice(db_session, run):
    job_id = make_job(db_session)
    assert jobs.claim(db_session, job_id) == 1  # another delivery is running it right now

    run(job_id, FakeProvider())

    assert state(db_session, job_id) == ("processing", 1, None)
    assert extractions(db_session) == []


def test_a_missing_job_is_ignored(run):
    run(999_999, FakeProvider())


def test_a_stale_job_is_reclaimed_and_the_old_runs_late_result_is_discarded(db_session, run):
    job_id = make_job(db_session)
    late = {**FakeProvider().extract((SAMPLES / "bl-1.pdf").read_bytes()).raw, "vessel": "LATE"}

    class HangsThenReturns(FakeProvider):
        """The first run hangs past ten minutes; meanwhile a second delivery takes the job."""

        def extract(self, pdf):
            db_session.execute(
                update(ExtractionJob)
                .where(ExtractionJob.id == job_id)
                .values(claimed_at=func.now() - timedelta(minutes=11))
            )
            db_session.commit()
            run(job_id, FakeProvider())  # the second run finishes first
            return ProviderResult(raw=late, model="fake")

    run(job_id, HangsThenReturns())

    assert state(db_session, job_id) == ("needs_review", 2, None)
    [result] = extractions(db_session)
    assert result.raw["vessel"] == "SAMPLE STAR"  # the second run's answer, not "LATE"


def test_a_crash_mid_job_is_recovered_at_worker_start(db_session, run, queue):
    job_id = make_job(db_session)
    other = make_job(db_session, "bl-2")
    assert jobs.claim(db_session, job_id) == 1  # then the worker died

    jobs.requeue_unfinished(sessions=lambda: nullcontext(db_session), enqueue_job=queue)

    assert state(db_session, job_id) == ("queued", 1, None)
    assert sorted(queue.sent) == [(job_id, 0), (other, 0)]
    run(job_id, FakeProvider())
    assert state(db_session, job_id) == ("needs_review", 2, None)


def test_startup_requeue_leaves_finished_jobs_alone(db_session, queue):
    done = make_job(db_session)
    failed = make_job(db_session, "bl-2")
    db_session.execute(
        update(ExtractionJob).where(ExtractionJob.id == done).values(status="needs_review")
    )
    db_session.execute(
        update(ExtractionJob).where(ExtractionJob.id == failed).values(status="failed")
    )
    db_session.commit()

    jobs.requeue_unfinished(sessions=lambda: nullcontext(db_session), enqueue_job=queue)

    assert queue.sent == []
    assert state(db_session, done)[0] == "needs_review"
    assert state(db_session, failed)[0] == "failed"


def test_more_than_four_attempts_fails_the_job(db_session, run):
    job_id = make_job(db_session)
    db_session.execute(update(ExtractionJob).values(attempts=4))
    db_session.commit()

    run(job_id, FakeProvider())

    assert state(db_session, job_id) == ("failed", 5, "too_many_attempts")
    assert extractions(db_session) == []


# --- Retries (D55) ---


def test_transient_twice_then_success(db_session, run, queue):
    job_id = make_job(db_session)
    provider = FakeProvider(fail_with=Transient("timeout"), times=2)

    run(job_id, provider)
    assert state(db_session, job_id) == ("queued", 1, "timeout")
    run(job_id, provider)
    assert state(db_session, job_id) == ("queued", 2, "timeout")
    run(job_id, provider)

    assert state(db_session, job_id) == ("needs_review", 3, None)
    assert queue.sent == [(job_id, 30), (job_id, 60)]
    assert len(extractions(db_session)) == 1


@pytest.mark.parametrize("code", ["rate_limited", "provider_error", "timeout"])
def test_transient_four_times_fails_with_its_kind(db_session, run, queue, code):
    job_id = make_job(db_session)
    provider = FakeProvider(fail_with=Transient(code), times=10)

    for _ in range(4):
        run(job_id, provider)

    assert state(db_session, job_id) == ("failed", 4, code)
    assert queue.sent == [(job_id, 30), (job_id, 60), (job_id, 120)]
    assert db_session.get(ExtractionJob, job_id).finished_at is not None
    assert extractions(db_session) == []


def test_invalid_output_once_then_success(db_session, run, queue):
    job_id = make_job(db_session)
    provider = FakeProvider(fail_with=InvalidOutput(), times=1)

    run(job_id, provider)
    assert state(db_session, job_id) == ("queued", 1, "invalid_output")
    run(job_id, provider)

    assert state(db_session, job_id) == ("needs_review", 2, None)
    assert queue.sent == [(job_id, 0)]


def test_invalid_output_twice_fails(db_session, run, queue):
    job_id = make_job(db_session)
    provider = FakeProvider(fail_with=InvalidOutput(), times=2)

    run(job_id, provider)
    run(job_id, provider)

    assert state(db_session, job_id) == ("failed", 2, "invalid_output")
    assert queue.sent == [(job_id, 0)]


class Sequence(FakeProvider):
    """Raises the given errors in order, then answers normally."""

    def __init__(self, *errors):
        super().__init__()
        self.errors = list(errors)

    def extract(self, pdf):
        if self.errors:
            raise self.errors.pop(0)
        return super().extract(pdf)


def test_invalid_output_is_retried_once_per_job_even_with_other_errors_between(
    db_session, run, queue
):
    job_id = make_job(db_session)
    provider = Sequence(InvalidOutput(), Transient("timeout"), InvalidOutput())

    for _ in range(3):
        run(job_id, provider)

    assert state(db_session, job_id) == ("failed", 3, "invalid_output")
    assert queue.sent == [(job_id, 0), (job_id, 60)]


def test_a_first_invalid_output_after_a_transient_error_still_gets_its_retry(
    db_session, run, queue
):
    job_id = make_job(db_session)
    provider = Sequence(Transient("timeout"), InvalidOutput())

    for _ in range(3):
        run(job_id, provider)

    assert state(db_session, job_id) == ("needs_review", 3, None)
    assert queue.sent == [(job_id, 30), (job_id, 0)]


def test_a_reply_that_fails_our_schema_counts_as_invalid_output(db_session, run, queue):
    job_id = make_job(db_session)

    class TooLong(FakeProvider):
        def extract(self, pdf):
            return ProviderResult(raw={"carrier": "x" * 500}, model="fake")

    run(job_id, TooLong())

    assert state(db_session, job_id) == ("queued", 1, "invalid_output")


def test_quota_exhausted_fails_at_once(db_session, run, queue):
    job_id = make_job(db_session)

    run(job_id, FakeProvider(fail_with=QuotaExhausted(), times=1))

    assert state(db_session, job_id) == ("failed", 1, "quota_exhausted")
    assert queue.sent == []


def test_a_provider_configuration_error_fails_at_once(db_session, run, queue):
    job_id = make_job(db_session)

    run(job_id, FakeProvider(fail_with=ProviderConfig(), times=1))

    assert state(db_session, job_id) == ("failed", 1, "provider_config")
    assert queue.sent == []


def test_anything_else_fails_as_internal_and_logs_the_traceback(db_session, run, queue, caplog):
    job_id = make_job(db_session)

    class Broken(FakeProvider):
        def extract(self, pdf):
            raise RuntimeError("something unexpected")

    with caplog.at_level(logging.ERROR, logger="app.jobs"):
        run(job_id, Broken())

    assert state(db_session, job_id) == ("failed", 1, "internal")
    assert queue.sent == []
    [record] = [r for r in caplog.records if r.name == "app.jobs"]
    assert record.exc_info is not None
    assert "something unexpected" in caplog.text
    assert "%PDF" not in caplog.text


def test_a_retry_from_an_old_run_is_fenced_out(db_session, run, queue):
    job_id = make_job(db_session)

    class FailsLate(FakeProvider):
        def extract(self, pdf):
            db_session.execute(
                update(ExtractionJob)
                .where(ExtractionJob.id == job_id)
                .values(claimed_at=func.now() - timedelta(minutes=11))
            )
            db_session.commit()
            run(job_id, FakeProvider())
            raise Transient("timeout")

    run(job_id, FailsLate())

    # The old run's timeout neither re-queued nor failed the finished job.
    assert state(db_session, job_id) == ("needs_review", 2, None)
    assert queue.sent == []


# --- The queue ---


def test_enqueue_is_called_only_after_the_commit(db_session, run):
    job_id = make_job(db_session)
    seen = []

    def watching(sent_id, countdown=0):
        seen.append((db_session.in_transaction(), state(db_session, sent_id)[0]))
        db_session.rollback()  # end the read that state() began

    jobs.run_job(
        job_id,
        provider=FakeProvider(fail_with=Transient("timeout"), times=1),
        sessions=lambda: nullcontext(db_session),
        enqueue_job=watching,
    )

    assert seen == [(False, "queued")]


def test_upload_enqueues_only_after_the_commit(make_client, db_session, monkeypatch):
    client = make_client("up@example.com")
    db_session.execute(update(User).values(can_extract=True))
    db_session.commit()
    seen = []

    def watching(job_id, countdown=0):
        seen.append(db_session.in_transaction())

    monkeypatch.setattr(jobs, "enqueue", watching)
    pdf = (SAMPLES / "bl-1.pdf").read_bytes()

    assert client.post("/api/documents", files={"file": ("a.pdf", pdf)}).status_code == 202
    assert seen == [False]


def test_enqueue_sends_only_the_id_with_its_delay(monkeypatch):
    sent = []
    monkeypatch.setattr(
        jobs.run_job_task, "apply_async", lambda *args, **kwargs: sent.append((args, kwargs))
    )

    jobs.enqueue(42, countdown=60)

    [(args, kwargs)] = sent
    assert args == ((42,),)
    assert kwargs["countdown"] == 60


def test_enqueue_with_the_queue_down_logs_and_leaves_the_job_queued(monkeypatch, caplog):
    def down(*args, **kwargs):
        raise OperationalError("Error 10061 connecting to 127.0.0.1:6379")

    monkeypatch.setattr(jobs.run_job_task, "apply_async", down)

    with caplog.at_level(logging.WARNING, logger="app.jobs"):
        jobs.enqueue(42)

    assert "42" in caplog.text and "queue" in caplog.text.lower()


def test_the_task_is_registered_with_late_acks():
    from app.worker import celery_app

    task = celery_app.tasks[jobs.run_job_task.name]
    assert task.acks_late is True
    assert task.reject_on_worker_lost is True


def test_the_worker_requeues_when_it_starts():
    from celery.signals import worker_ready

    # Celery keeps weak references to receivers unless told otherwise.
    receivers = [r() if isinstance(r, weakref.ref) else r for _, r in worker_ready.receivers]
    assert jobs.on_worker_ready in receivers


def test_deleting_a_job_removes_its_extraction(db_session, run):
    job_id = make_job(db_session)
    run(job_id, FakeProvider())

    db_session.execute(text("DELETE FROM extraction_jobs WHERE id = :id"), {"id": job_id})
    db_session.commit()

    assert extractions(db_session) == []


# --- GET /api/jobs/{id} with results ---


def test_a_job_in_review_shows_its_fields_and_warnings(make_client, db_session, run):
    alice = make_client("alice@example.com")
    job_id = make_job(db_session, "bl-2", email="alice@example.com")
    run(job_id, FakeProvider())

    body = alice.get(f"/api/jobs/{job_id}").json()

    assert body["status"] == "needs_review"
    assert (body["model"], body["prompt_version"]) == ("fake", PROMPT_VERSION)
    assert body["fields"]["carrier"] == "FICTIONAL PACIFIC SHIPPING"
    assert len(body["fields"]["containers"]) == 4
    assert [w["field"] for w in body["warnings"]] == ["containers.1.number"]
    assert body["message"] is None


def test_a_confirmed_job_still_shows_its_fields(make_client, db_session, run):
    alice = make_client("alice@example.com")
    job_id = make_job(db_session, "bl-1", email="alice@example.com")
    run(job_id, FakeProvider())
    db_session.execute(update(ExtractionJob).values(status="confirmed"))
    db_session.commit()

    body = alice.get(f"/api/jobs/{job_id}").json()

    assert body["fields"]["bl_number"] == "SOL2026000101"


def test_a_failed_job_shows_a_plain_message(make_client, db_session, run):
    alice = make_client("alice@example.com")
    job_id = make_job(db_session, email="alice@example.com")
    run(job_id, FakeProvider(fail_with=QuotaExhausted(), times=1))

    body = alice.get(f"/api/jobs/{job_id}").json()

    assert (body["status"], body["error_code"]) == ("failed", "quota_exhausted")
    assert body["message"].startswith("Today's free extraction quota is used up.")
    assert body["fields"] is None and body["warnings"] is None


def test_a_queued_job_has_no_results_or_message(make_client, db_session, run):
    alice = make_client("alice@example.com")
    job_id = make_job(db_session, email="alice@example.com")
    run(job_id, FakeProvider(fail_with=Transient("timeout"), times=1))

    body = alice.get(f"/api/jobs/{job_id}").json()

    # A retry is coming: the error of the last attempt is kept, but it is not a failure yet.
    assert (body["status"], body["error_code"], body["message"]) == ("queued", "timeout", None)
    assert body["fields"] is None and body["model"] is None


def test_someone_elses_results_are_a_404(make_client, db_session, run):
    make_client("alice@example.com")
    bob = make_client("bob@example.com")
    job_id = make_job(db_session, email="alice@example.com")
    run(job_id, FakeProvider())

    response = bob.get(f"/api/jobs/{job_id}")

    assert response.status_code == 404
    assert "SOL2026000101" not in response.text


def test_one_extraction_per_job_at_most(db_session, run):
    from sqlalchemy.exc import IntegrityError

    job_id = make_job(db_session)
    run(job_id, FakeProvider())

    db_session.add(Extraction(job_id=job_id, model="x", prompt_version="x", raw={}, warnings=[]))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
