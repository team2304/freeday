"""Extraction jobs on the queue (D55, D56).

The queue only carries job ids and may deliver one twice or lose it; PostgreSQL decides who works
on a job. A run claims the job with one conditional UPDATE that also counts the attempt, calls the
provider with no transaction open, and writes its outcome only if the job is still its own: still
`processing` with the attempt number it claimed (the fence). A run that lost the job to a newer
one writes nothing.
"""

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager

from celery.signals import worker_ready
from pydantic import ValidationError
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.db import get_engine
from app.extraction import (
    PROMPT_VERSION,
    ExtractedFields,
    InvalidOutput,
    Provider,
    ProviderConfig,
    QuotaExhausted,
    Transient,
    get_provider,
    validate,
)
from app.models import Document, Extraction, ExtractionJob, Port
from app.worker import celery_app

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 4
RETRY_BASE_SECONDS = 30  # transient errors wait 30, 60, 120 s

Sessions = Callable[[], AbstractContextManager[Session]]
Enqueue = Callable[..., None]


def new_session() -> Session:
    return Session(get_engine())


# --- The queue ---


@celery_app.task(name="app.jobs.run_job", acks_late=True, reject_on_worker_lost=True)
def run_job_task(job_id: int) -> None:
    run_job(job_id)


def enqueue(job_id: int, countdown: float = 0) -> None:
    """Send a committed job's id (and nothing else) to the worker."""
    try:
        run_job_task.apply_async((job_id,), countdown=countdown)
    except Exception:  # Redis down: kombu raises OperationalError, or the client's own errors
        # The job stays queued in the database; the next worker start sends it again.
        log.warning("Could not put job %s on the queue; it stays queued.", job_id)


@worker_ready.connect
def on_worker_ready(**_: object) -> None:
    requeue_unfinished()


def requeue_unfinished(sessions: Sessions = new_session, enqueue_job: Enqueue | None = None):
    """At worker start nothing can be running: there is one solo worker (D10, D11). So every
    `processing` job was cut off by a crash; put it back and resend every queued job."""
    enqueue_job = enqueue_job or enqueue
    with sessions() as db:
        db.execute(
            update(ExtractionJob)
            .where(ExtractionJob.status == "processing")
            .values(status="queued")
            .execution_options(synchronize_session=False)
        )
        job_ids = db.scalars(
            select(ExtractionJob.id)
            .where(ExtractionJob.status == "queued")
            .order_by(ExtractionJob.id)
        ).all()
        db.commit()
    for job_id in job_ids:
        enqueue_job(job_id)


# --- One run of a job ---


def claim(db: Session, job_id: int) -> int | None:
    """Take the job if it is waiting, or if its last run has been silent for 10 minutes.
    Returns my attempt number, or None when someone else has it or it is finished."""
    attempt = db.execute(
        text(
            "UPDATE extraction_jobs"
            " SET status = 'processing', attempts = attempts + 1, claimed_at = now()"
            " WHERE id = :id AND (status = 'queued' OR"
            "  (status = 'processing' AND claimed_at < now() - interval '10 minutes'))"
            " RETURNING attempts"
        ),
        {"id": job_id},
    ).scalar_one_or_none()
    db.commit()
    return attempt


def fenced_update(db: Session, job_id: int, attempt: int, **values) -> bool:
    """Change the job only if this run still owns it. True if it did."""
    result = db.execute(
        update(ExtractionJob)
        .where(
            ExtractionJob.id == job_id,
            ExtractionJob.status == "processing",
            ExtractionJob.attempts == attempt,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def run_job(
    job_id: int,
    provider: Provider | None = None,
    sessions: Sessions = new_session,
    enqueue_job: Enqueue | None = None,
) -> None:
    enqueue_job = enqueue_job or enqueue
    with sessions() as db:
        attempt = claim(db, job_id)
        if attempt is None:
            return
        if attempt > MAX_ATTEMPTS:
            # Delivered again and again, for example by a worker that keeps crashing on it.
            finish(db, job_id, attempt, "too_many_attempts", retry_in=None, enqueue_job=enqueue_job)
            return
        pdf, invalid_outputs = db.execute(
            select(Document.content, ExtractionJob.invalid_outputs)
            .join(ExtractionJob.document)
            .where(ExtractionJob.id == job_id)
        ).one()
        db.commit()  # no transaction stays open while the provider works (up to a minute)

        retry_in = None
        extra: dict = {}
        try:
            result = (provider or get_provider()).extract(pdf)
            try:
                fields = ExtractedFields.model_validate(result.raw)
            except ValidationError:
                raise InvalidOutput("The reply did not fit the schema.") from None
        except Transient as error:
            code = error.code
            if attempt < MAX_ATTEMPTS:
                retry_in = RETRY_BASE_SECONDS * 2 ** (attempt - 1)
        except InvalidOutput:
            code = "invalid_output"
            extra = {"invalid_outputs": ExtractionJob.invalid_outputs + 1}
            if invalid_outputs == 0 and attempt < MAX_ATTEMPTS:
                retry_in = 0  # once per job, at once
        except QuotaExhausted:
            code = "quota_exhausted"  # a retry today cannot help
        except ProviderConfig:
            code = "provider_config"  # bad key, model or request: needs a person
        except Exception:
            # The traceback is logged; never the PDF or any key, which are not in it.
            log.exception("Extraction job %s failed", job_id)
            code = "internal"
        else:
            save_result(db, job_id, attempt, fields, result.model)
            return
        finish(db, job_id, attempt, code, retry_in, enqueue_job, **extra)


def save_result(
    db: Session, job_id: int, attempt: int, fields: ExtractedFields, model: str
) -> None:
    """Store the checked fields with their warnings, for a person to review (D4)."""
    warnings = validate(fields, set(db.scalars(select(Port.code))))
    if not fenced_update(
        db, job_id, attempt, status="needs_review", error_code=None, finished_at=func.now()
    ):
        db.rollback()
        log.info("Job %s attempt %s lost the job to a newer run; result discarded", job_id, attempt)
        return
    db.add(
        Extraction(
            job_id=job_id,
            model=model[:80],
            prompt_version=PROMPT_VERSION,
            raw=fields.model_dump(),
            warnings=warnings,
        )
    )
    db.commit()


def finish(
    db: Session,
    job_id: int,
    attempt: int,
    code: str,
    retry_in: float | None,
    enqueue_job: Enqueue,
    **extra,
) -> None:
    """Back to the queue with `code` noted (retry_in seconds), or failed for good. `extra`
    holds more columns to set in the same fenced update."""
    if retry_in is None:
        values = {"status": "failed", "finished_at": func.now()}
    else:
        values = {"status": "queued"}
    if not fenced_update(db, job_id, attempt, error_code=code, **values, **extra):
        db.rollback()
        return
    db.commit()
    if retry_in is not None:
        # Only after the commit, so the next run finds the job queued.
        enqueue_job(job_id, countdown=retry_in)
