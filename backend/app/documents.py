"""Uploaded B/L PDFs, their extraction jobs and the sample files. Every query is filtered by the
owner; another user's document or job is a 404."""

import hashlib
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Annotated

import anyio.from_thread
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from starlette.datastructures import UploadFile

from app import caps, jobs, pdfcheck, ratelimit
from app.auth import CurrentUser, DbSession
from app.common import Input, Now, Output, check_id, invalid, not_found
from app.extraction import error_message, extraction_available
from app.extraction.schema import MAX_CONTAINERS
from app.fields import ContainerNumber, Day, EquipmentType
from app.models import Container, Document, ExtractionJob, Shipment, User
from app.shipments import DUPLICATE_CONTAINER, DUPLICATE_SHIPMENT, ShipmentCreate

router = APIRouter(tags=["documents"])

MAX_FILE_BYTES = 2 * 1024 * 1024
# The multipart wrapping around the file (boundaries, part headers) gets 64 KiB on top (D53).
MAX_UPLOAD_BODY = MAX_FILE_BYTES + 64 * 1024
MAX_PAGES = 3
MAX_FILENAME = 120
FALLBACK_FILENAME = "document.pdf"
NOT_INVITED = "Live extraction needs an invite code. You can still add shipments by hand."
UNAVAILABLE = "Live extraction is not available right now. You can add shipments by hand."

SAMPLES_DIR = Path(__file__).parent / "samples"
# A fixed list read once: a requested name is only ever looked up in it, never joined to a path.
SAMPLE_NAMES = frozenset(path.name for path in SAMPLES_DIR.glob("*.pdf"))


class UploadOut(Output):
    document_id: int
    job_id: int
    duplicate: bool


class DocumentOut(Output):
    id: int
    filename: str
    size: int
    pages: int
    shipment_id: int | None
    created_at: datetime
    job_id: int | None
    status: str | None
    error_code: str | None


class JobOut(Output):
    id: int
    document_id: int
    status: str
    attempts: int
    error_code: str | None
    message: str | None = None  # for a failed job, in plain words (the UI shows it as is)
    # Results, for a job in review or confirmed. Untrusted until the person confirms them.
    model: str | None = None
    prompt_version: str | None = None
    fields: dict | None = None
    warnings: list[dict] | None = None


def clean_filename(name: str | None) -> str:
    """Keep only the base name, and only if it is short and printable. Shown, never trusted."""
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not base or len(base) > MAX_FILENAME or not base.isprintable():
        return FALLBACK_FILENAME
    return base


def read_upload(request: Request) -> tuple[str, bytes]:
    """Read the one file part of the multipart body.

    The route is synchronous (it uses the database), so the async form parser is called through
    anyio. One file part and no other fields; anything bigger than the route limit is a 413.
    """
    form = anyio.from_thread.run(partial(request.form, max_files=1, max_fields=0))
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise invalid("file", "Choose a PDF file to upload.")
        content = upload.file.read(MAX_FILE_BYTES + 1)
        filename = clean_filename(upload.filename)
    finally:
        anyio.from_thread.run(form.close)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, "The file is larger than 2 MB.")
    return filename, content


def count_pages(content: bytes) -> int:
    """Never trust the name or the extension: check what the bytes are (D53)."""
    if not content.startswith(b"%PDF-"):
        raise invalid("file", "This is not a PDF file.")
    try:
        # In a child process with a timeout and memory limit: a hostile PDF can be small on
        # disk and huge when decompressed (D74).
        pages = pdfcheck.count_pages(content)
    except pdfcheck.UnreadablePdf:
        raise invalid("file", "Not a readable PDF.") from None
    except pdfcheck.EncryptedPdf:
        raise invalid(
            "file", "This PDF is protected with a password. Upload one without."
        ) from None
    if not 1 <= pages <= MAX_PAGES:
        raise invalid("file", "A B/L must have 1 to 3 pages.")
    return pages


def latest_job_id():
    """The newest job of the document in the surrounding query (a manual retry adds one, D56)."""
    return (
        select(func.max(ExtractionJob.id))
        .where(ExtractionJob.document_id == Document.id)
        .correlate(Document)
        .scalar_subquery()
    )


def find_duplicate(db: Session, owner_id: int, sha256: str) -> UploadOut | None:
    row = db.execute(
        select(Document.id, latest_job_id()).where(
            Document.owner_id == owner_id, Document.sha256 == sha256
        )
    ).one_or_none()
    if row is None:
        return None
    return UploadOut(document_id=row[0], job_id=row[1], duplicate=True)


def get_document(db: Session, user: User, document_id: int) -> Document:
    check_id(document_id)
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.owner_id == user.id)
    )
    if document is None:
        raise not_found()
    return document


@router.post("/documents", status_code=202, response_model=UploadOut, max_body_size=MAX_UPLOAD_BODY)
def upload_document(request: Request, user: CurrentUser, db: DbSession):
    """Store a B/L PDF and queue its extraction. Answers before the extraction runs (202)."""
    # The checks that need no file come first. The route takes the Request rather than a File
    # parameter because FastAPI reads a File parameter before running any of them.
    if not user.can_extract:
        raise HTTPException(403, NOT_INVITED)
    if not extraction_available():
        raise HTTPException(503, UNAVAILABLE)
    ratelimit.check("20/hour", "upload", str(user.id))
    caps.check_documents(db, user)
    owner_id = user.id
    db.rollback()  # a slow upload must not hold a database connection while it arrives

    filename, content = read_upload(request)
    pages = count_pages(content)
    sha256 = hashlib.sha256(content).hexdigest()

    if duplicate := find_duplicate(db, owner_id, sha256):
        return duplicate
    job = ExtractionJob(status="queued")
    document = Document(
        owner_id=owner_id,
        filename=filename,
        content=content,
        sha256=sha256,
        size=len(content),
        pages=pages,
        jobs=[job],
    )
    db.add(document)
    try:
        db.flush()
        created = UploadOut(document_id=document.id, job_id=job.id, duplicate=False)
        db.commit()  # the document and its queued job together
    except IntegrityError:
        # The same file sent twice at the same moment: the other request stored it first.
        db.rollback()
        if duplicate := find_duplicate(db, owner_id, sha256):
            return duplicate
        raise
    # Only after the commit, so the worker always finds the job (D55).
    jobs.enqueue(created.job_id)
    return created


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(user: CurrentUser, db: DbSession):
    """My documents, newest first, each with its latest job. The PDF bytes are not read."""
    rows = db.execute(
        select(
            Document.id,
            Document.filename,
            Document.size,
            Document.pages,
            Document.shipment_id,
            Document.created_at,
            ExtractionJob.id.label("job_id"),
            ExtractionJob.status,
            ExtractionJob.error_code,
        )
        .outerjoin(ExtractionJob, ExtractionJob.id == latest_job_id())
        .where(Document.owner_id == user.id)
        .order_by(Document.created_at.desc(), Document.id.desc())
    ).all()
    return [DocumentOut.model_validate(dict(row._mapping)) for row in rows]


@router.get("/documents/{document_id}/file")
def document_file(document_id: int, user: CurrentUser, db: DbSession) -> Response:
    """The PDF for the browser's own viewer, under a fixed name (D53)."""
    check_id(document_id)
    content = db.scalar(
        select(Document.content).where(Document.id == document_id, Document.owner_id == user.id)
    )
    if content is None:
        raise not_found()
    return Response(
        content,
        media_type="application/pdf",
        headers={
            # Never the user's file name in a header.
            "Content-Disposition": f'inline; filename="{FALLBACK_FILENAME}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: int, user: CurrentUser, db: DbSession) -> None:
    # The database removes its jobs and their results in the same statement.
    db.delete(get_document(db, user, document_id))
    db.commit()


@router.get("/jobs/{job_id}", response_model=JobOut)
def read_job(job_id: int, user: CurrentUser, db: DbSession):
    check_id(job_id)
    job = db.scalar(
        select(ExtractionJob)
        .join(ExtractionJob.document)
        .where(ExtractionJob.id == job_id, Document.owner_id == user.id)
        .options(joinedload(ExtractionJob.extraction))
    )
    if job is None:
        raise not_found()
    out = JobOut.model_validate(job)
    if job.status == "failed":
        out.message = error_message(job.error_code)
    if job.status in ("needs_review", "confirmed") and job.extraction is not None:
        result = job.extraction
        out.model, out.prompt_version = result.model, result.prompt_version
        out.fields, out.warnings = result.raw, result.warnings
    return out


class ConfirmContainer(Input):
    number: ContainerNumber
    iso_type: EquipmentType | None = None
    discharge_date: Day | None = None


class ConfirmBody(ShipmentCreate):
    """The fields as the person reviewed them. The extraction itself is never copied (D4)."""

    containers: Annotated[list[ConfirmContainer], Field(max_length=MAX_CONTAINERS)] = []


class ConfirmOut(Output):
    shipment_id: int


def get_job_for_update(db: Session, user: User, job_id: int) -> ExtractionJob:
    """Locks the job row: two confirms (or retries) at the same moment run one at a time."""
    check_id(job_id)
    job = db.scalar(
        select(ExtractionJob)
        .join(ExtractionJob.document)
        .where(ExtractionJob.id == job_id, Document.owner_id == user.id)
        .with_for_update(of=ExtractionJob)
    )
    if job is None:
        raise not_found()
    return job


@router.post("/jobs/{job_id}/confirm", status_code=201, response_model=ConfirmOut)
def confirm_job(job_id: int, body: ConfirmBody, user: CurrentUser, db: DbSession, now: Now):
    """Reviewed fields become a shipment and its containers, in one transaction."""
    job = get_job_for_update(db, user, job_id)
    if job.status != "needs_review" or job.extraction is None:
        raise HTTPException(409, "Only an extraction waiting for review can be confirmed.")
    caps.check_shipments(db, user)
    if body.containers:
        caps.check_containers(db, user, adding=len(body.containers))
    numbers = [c.number for c in body.containers]
    if len(set(numbers)) != len(numbers):
        raise HTTPException(409, DUPLICATE_CONTAINER)

    shipment = Shipment(
        owner_id=user.id,
        **body.model_dump(exclude={"containers"}),
        containers=[Container(**c.model_dump()) for c in body.containers],
    )
    db.add(shipment)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, DUPLICATE_SHIPMENT) from None
    job.document.shipment_id = shipment.id
    job.extraction.confirmed_at = now
    job.status, job.finished_at = "confirmed", now
    shipment_id = shipment.id
    db.commit()
    return ConfirmOut(shipment_id=shipment_id)


@router.post("/jobs/{job_id}/retry", status_code=201, response_model=JobOut)
def retry_job(job_id: int, user: CurrentUser, db: DbSession):
    """A manual retry is a new job for the same document (D56)."""
    job = get_job_for_update(db, user, job_id)
    if job.status != "failed":
        raise HTTPException(409, "Only a failed extraction can be tried again.")
    new_job = ExtractionJob(document_id=job.document_id, status="queued", attempts=0)
    db.add(new_job)
    db.flush()
    out = JobOut.model_validate(new_job)
    db.commit()
    jobs.enqueue(out.id)  # only after the commit (D55)
    return out


@router.get("/samples/{name}")
def sample(name: str) -> Response:
    """One of the synthetic sample B/Ls, for anyone to try (no login)."""
    if name not in SAMPLE_NAMES:
        raise not_found()
    return Response(
        (SAMPLES_DIR / name).read_bytes(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
