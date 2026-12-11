"""Document upload, listing, download, jobs and samples (task 3.1, D51, D53)."""

import hashlib
import random
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import SecretStr
from pypdf import PdfWriter
from sqlalchemy import func, select, update

from app import caps, documents, jobs
from app.config import get_settings
from app.models import Document, ExtractionJob, User

SAMPLES = Path(__file__).parents[1] / "app" / "samples"
MiB = 1024 * 1024


def pdf(pages: int = 1, password: str | None = None, label: str = "") -> bytes:
    """A tiny PDF made with pypdf. `label` makes otherwise equal files differ."""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if label:
        writer.add_metadata({"/Title": label})
    if password:
        writer.encrypt(user_password=password, algorithm="RC4-128")  # no extra packages
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def pdf_of_size(size: int) -> bytes:
    """A valid one-page PDF of exactly `size` bytes, padded with an attachment."""
    noise = random.Random(7).randbytes(size)
    padding = size // 2
    for _ in range(10):
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.add_attachment("padding.bin", noise[:padding])
        out = BytesIO()
        writer.write(out)
        data = out.getvalue()
        if len(data) == size:
            return data
        padding += size - len(data)
    raise AssertionError("could not reach the size")


def upload(client, content: bytes, filename: str = "bl.pdf", content_type="application/pdf"):
    return client.post("/api/documents", files={"file": (filename, content, content_type)})


def count(db_session, model):
    return db_session.scalar(select(func.count()).select_from(model))


@pytest.fixture
def enqueued(monkeypatch):
    """Job ids handed to the queue (3.2 does the real work)."""
    calls = []
    monkeypatch.setattr(jobs, "enqueue", calls.append)
    return calls


@pytest.fixture
def invited(make_client, db_session):
    def make(email: str):
        client = make_client(email)
        db_session.execute(update(User).where(User.email == email).values(can_extract=True))
        db_session.commit()
        return client

    return make


@pytest.fixture
def carol(invited):
    return invited("carol@example.com")


@pytest.fixture
def dave(invited):
    return invited("dave@example.com")


# --- Upload: success and dedupe ---


@pytest.mark.parametrize("name, pages", [("bl-1.pdf", 1), ("bl-2.pdf", 2), ("bl-3-scanned.pdf", 1)])
def test_each_sample_uploads_with_a_queued_job(carol, db_session, enqueued, name, pages):
    content = (SAMPLES / name).read_bytes()

    response = upload(carol, content, filename=name)

    assert response.status_code == 202, response.text
    body = response.json()
    assert set(body) == {"document_id", "job_id", "duplicate"}
    assert body["duplicate"] is False
    document = db_session.get(Document, body["document_id"])
    assert document.filename == name
    assert document.content == content
    assert document.sha256 == hashlib.sha256(content).hexdigest()
    assert (document.size, document.pages, document.shipment_id) == (len(content), pages, None)
    job = db_session.get(ExtractionJob, body["job_id"])
    assert (job.document_id, job.status, job.attempts, job.error_code) == (
        document.id,
        "queued",
        0,
        None,
    )
    assert enqueued == [job.id]


def test_the_same_file_twice_returns_the_existing_document(carol, dave, db_session, enqueued):
    content = pdf()
    first = upload(carol, content).json()

    again = upload(carol, content, filename="renamed.pdf")

    assert again.status_code == 202
    assert again.json() == {**first, "duplicate": True}
    assert count(db_session, Document) == 1
    assert count(db_session, ExtractionJob) == 1
    assert enqueued == [first["job_id"]]
    # Dedupe is per owner: someone else's copy is their own document.
    theirs = upload(dave, content).json()
    assert theirs["duplicate"] is False and theirs["document_id"] != first["document_id"]


def test_the_same_file_at_the_same_moment_is_still_one_document(
    carol, db_session, enqueued, monkeypatch
):
    content = pdf()
    first = upload(carol, content).json()
    # The second request looks before the first has committed, so it sees no duplicate and
    # runs into the unique constraint instead.
    real = documents.find_duplicate
    looks = []

    def too_early(*args):
        looks.append(args)
        return None if len(looks) == 1 else real(*args)

    monkeypatch.setattr(documents, "find_duplicate", too_early)

    response = upload(carol, content)

    assert response.status_code == 202
    assert response.json() == {**first, "duplicate": True}
    assert count(db_session, Document) == 1
    assert count(db_session, ExtractionJob) == 1
    assert enqueued == [first["job_id"]]


def test_a_duplicate_returns_the_latest_job(carol, db_session, enqueued):
    content = pdf()
    first = upload(carol, content).json()
    newer = ExtractionJob(document_id=first["document_id"], status="queued")
    db_session.add(newer)
    db_session.commit()

    assert upload(carol, content).json()["job_id"] == newer.id


# --- Upload: who may upload ---


def test_uploading_needs_a_login(client, db_session):
    assert upload(client, pdf()).status_code == 401
    assert count(db_session, Document) == 0


def test_uploading_needs_an_invite(alice, db_session, enqueued):
    response = upload(alice, pdf())

    assert response.status_code == 403
    assert response.json() == {
        "detail": "Live extraction needs an invite code. You can still add shipments by hand."
    }
    assert count(db_session, Document) == 0
    assert enqueued == []


def test_without_a_gemini_key_upload_is_unavailable(carol, db_session, enqueued, monkeypatch):
    monkeypatch.setattr(get_settings(), "extraction_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    response = upload(carol, pdf())

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Live extraction is not available right now. You can add shipments by hand."
    }
    assert count(db_session, Document) == 0
    assert count(db_session, ExtractionJob) == 0
    assert enqueued == []


def test_with_a_gemini_key_upload_works(carol, enqueued, monkeypatch):
    monkeypatch.setattr(get_settings(), "extraction_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k" * 39))

    assert upload(carol, pdf()).status_code == 202


def test_a_decompression_bomb_is_refused_and_not_stored(carol, db_session, enqueued, monkeypatch):
    from app import pdfcheck
    from tests.test_pdfcheck import bomb

    monkeypatch.setattr(pdfcheck, "TIMEOUT_SECONDS", 1)
    content = bomb(streams=8, megabytes=pdfcheck.MAX_STREAM_BYTES // MiB - 1)

    response = upload(carol, content)

    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == "Not a readable PDF."
    assert count(db_session, Document) == 0
    assert enqueued == []


def test_the_documents_cap_matches_the_decision():
    assert caps.MAX_DOCUMENTS == 20


def test_one_document_over_the_cap_is_409(carol, dave, db_session, monkeypatch, enqueued):
    monkeypatch.setattr(caps, "MAX_DOCUMENTS", 2)
    upload(carol, pdf(label="one"))
    upload(carol, pdf(label="two"))

    response = upload(carol, pdf(label="three"))

    assert response.status_code == 409
    assert response.json() == {"detail": "Limit reached: an account can have at most 2 documents."}
    assert count(db_session, Document) == 2
    assert upload(dave, pdf(label="three")).status_code == 202


def test_uploads_are_limited_per_user_per_hour(carol, dave, enqueued):
    content = pdf()

    statuses = [upload(carol, content).status_code for _ in range(21)]

    assert statuses == [202] * 20 + [429]
    assert upload(dave, content).status_code == 202


# --- Upload: the file itself (D53) ---


def test_a_file_of_exactly_2_mib_is_accepted(carol, enqueued):
    content = pdf_of_size(2 * MiB)

    assert upload(carol, content).status_code == 202


def test_one_byte_over_2_mib_is_413_json(carol, db_session, enqueued):
    response = upload(carol, pdf_of_size(2 * MiB + 1))

    assert response.status_code == 413
    assert response.json() == {"detail": "The file is larger than 2 MB."}
    assert count(db_session, Document) == 0


def test_a_body_over_the_route_limit_is_413_json(carol, db_session, enqueued):
    response = upload(carol, b"%PDF-" + b"a" * (3 * MiB))

    assert response.status_code == 413
    assert response.headers["content-type"] == "application/json"
    assert count(db_session, Document) == 0


def test_other_routes_keep_the_small_body_limit(carol):
    big = {"carrier": "a" * 70_000, "bl_number": "X"}

    assert carol.post("/api/shipments", json=big).status_code == 413


PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000")


@pytest.mark.parametrize(
    "content, message",
    [
        (PNG, "This is not a PDF file."),
        (b"", "This is not a PDF file."),
        (b"%PDF-1.7\nthis is not really a pdf", "Not a readable PDF."),
        (pdf()[:300], "Not a readable PDF."),
        (pdf(password="secret"), "This PDF is protected with a password. Upload one without."),
        (pdf(pages=0), "A B/L must have 1 to 3 pages."),
        (pdf(pages=4), "A B/L must have 1 to 3 pages."),
    ],
    ids=["png-renamed", "empty", "garbage", "truncated", "encrypted", "no-pages", "4-pages"],
)
def test_bad_files_are_422_and_store_nothing(carol, db_session, enqueued, content, message):
    response = upload(carol, content, filename="looks-like.pdf")

    assert response.status_code == 422
    assert response.json()["detail"] == [
        {"loc": ["body", "file"], "msg": message, "type": "value_error"}
    ]
    assert count(db_session, Document) == 0
    assert enqueued == []


def test_three_pages_are_fine(carol, enqueued):
    assert upload(carol, pdf(pages=3)).status_code == 202


def test_two_file_parts_are_refused(carol, db_session, enqueued):
    files = [("file", ("a.pdf", pdf(label="a"))), ("file", ("b.pdf", pdf(label="b")))]

    response = carol.post("/api/documents", files=files)

    assert response.status_code == 400
    assert count(db_session, Document) == 0


def test_extra_form_fields_are_refused(carol, db_session, enqueued):
    response = carol.post(
        "/api/documents", files={"file": ("a.pdf", pdf())}, data={"owner_id": "1"}
    )

    assert response.status_code == 400
    assert count(db_session, Document) == 0


@pytest.mark.parametrize(
    "send",
    [
        lambda c: c.post("/api/documents", files={"other": ("a.pdf", pdf())}),
        lambda c: c.post("/api/documents", json={"file": "JVBERi0="}),
        lambda c: c.post("/api/documents"),
    ],
    ids=["wrong-field", "json", "nothing"],
)
def test_a_missing_file_is_422(carol, db_session, send):
    response = send(carol)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "file"]
    assert count(db_session, Document) == 0


@pytest.mark.parametrize(
    "sent, stored",
    [
        ("bl.pdf", "bl.pdf"),
        ("C:\\Users\\ops\\Documents\\bl 7.pdf", "bl 7.pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("  spaced.pdf  ", "spaced.pdf"),
        ("résumé.pdf", "résumé.pdf"),
        ("a" * 116 + ".pdf", "a" * 116 + ".pdf"),
        ("a" * 117 + ".pdf", "document.pdf"),
        ("tab\there.pdf", "document.pdf"),
        ("nul\x00here.pdf", "document.pdf"),
        ("bidi\u202eFDP.exe", "document.pdf"),
        ("", "document.pdf"),
        ("/", "document.pdf"),
        (None, "document.pdf"),
    ],
)
def test_the_filename_is_cleaned(sent, stored):
    assert documents.clean_filename(sent) == stored


@pytest.mark.parametrize(
    "sent, stored",
    [
        ("C:\\Users\\ops\\Documents\\bl 7.pdf", "bl 7.pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("résumé.pdf", "résumé.pdf"),
        ("a" * 117 + ".pdf", "document.pdf"),
    ],
)
def test_the_stored_filename_is_the_cleaned_one(carol, db_session, enqueued, sent, stored):
    response = upload(carol, pdf(), filename=sent)

    assert response.status_code == 202, response.text
    assert db_session.get(Document, response.json()["document_id"]).filename == stored


# --- Reading, downloading and deleting ---


def test_my_documents_newest_first_with_their_latest_job(carol, dave, db_session, enqueued):
    first = upload(carol, pdf(label="one"), filename="one.pdf").json()
    second = upload(carol, pdf(label="two"), filename="two.pdf").json()
    db_session.execute(
        update(ExtractionJob)
        .where(ExtractionJob.id == first["job_id"])
        .values(status="failed", error_code="timeout")
    )
    db_session.commit()

    listed = carol.get("/api/documents").json()

    assert [d["id"] for d in listed] == [second["document_id"], first["document_id"]]
    assert listed[1] == {
        "id": first["document_id"],
        "filename": "one.pdf",
        "size": listed[1]["size"],
        "pages": 1,
        "shipment_id": None,
        "created_at": listed[1]["created_at"],
        "job_id": first["job_id"],
        "status": "failed",
        "error_code": "timeout",
    }
    assert listed[0]["status"] == "queued"
    assert dave.get("/api/documents").json() == []


def test_listing_does_not_load_the_pdf_bytes(carol, db_session, enqueued, engine):
    upload(carol, pdf())
    statements = []

    from sqlalchemy import event

    def note(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", note)
    try:
        assert carol.get("/api/documents").status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", note)
    reads = [s for s in statements if "FROM documents" in s]
    assert reads and not any("documents.content" in s for s in reads)


def test_the_file_is_served_inline_under_a_fixed_name(carol, enqueued):
    content = pdf()
    sent = upload(carol, content, filename='my "secret" B;L.pdf')
    document_id = sent.json()["document_id"]

    response = carol.get(f"/api/documents/{document_id}/file")

    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'inline; filename="document.pdf"'
    assert response.headers["cache-control"] == "private, no-store"


def test_deleting_a_document_removes_its_jobs(carol, db_session, enqueued):
    body = upload(carol, pdf()).json()

    assert carol.delete(f"/api/documents/{body['document_id']}").status_code == 204
    assert count(db_session, Document) == 0
    assert count(db_session, ExtractionJob) == 0
    assert carol.get(f"/api/jobs/{body['job_id']}").status_code == 404


def test_a_job_shows_its_state(carol, enqueued):
    body = upload(carol, pdf()).json()

    response = carol.get(f"/api/jobs/{body['job_id']}")

    assert response.status_code == 200
    assert response.json() == {
        "id": body["job_id"],
        "document_id": body["document_id"],
        "status": "queued",
        "attempts": 0,
        "error_code": None,
        "message": None,
        "model": None,
        "prompt_version": None,
        "fields": None,
        "warnings": None,
    }


def test_deleting_a_shipment_keeps_its_document(carol, db_session, enqueued):
    body = upload(carol, pdf()).json()
    shipment = carol.post("/api/shipments", json={"carrier": "A", "bl_number": "B"}).json()
    db_session.execute(
        update(Document)
        .where(Document.id == body["document_id"])
        .values(shipment_id=shipment["id"])
    )
    db_session.commit()

    carol.delete(f"/api/shipments/{shipment['id']}")

    db_session.expire_all()
    assert db_session.get(Document, body["document_id"]).shipment_id is None


def test_deleting_the_account_removes_its_documents(carol, db_session, enqueued):
    upload(carol, pdf())

    db_session.execute(User.__table__.delete().where(User.email == "carol@example.com"))
    db_session.commit()

    assert count(db_session, Document) == 0
    assert count(db_session, ExtractionJob) == 0


# --- Access ---

PRIVATE_ROUTES = [
    ("POST", "/api/documents"),
    ("GET", "/api/documents"),
    ("GET", "/api/documents/1/file"),
    ("DELETE", "/api/documents/1"),
    ("GET", "/api/jobs/1"),
]


@pytest.mark.parametrize("method, url", PRIVATE_ROUTES)
def test_every_document_route_needs_a_login(client, method, url):
    assert client.request(method, url).status_code == 401


@pytest.mark.parametrize(
    "method, url",
    [
        ("GET", "/api/documents/{document}/file"),
        ("DELETE", "/api/documents/{document}"),
        ("GET", "/api/jobs/{job}"),
    ],
)
def test_someone_elses_document_or_job_looks_like_a_missing_one(
    carol, dave, db_session, enqueued, method, url
):
    body = upload(carol, pdf()).json()

    def call(document, job):
        return dave.request(method, url.format(document=document, job=job))

    theirs = call(body["document_id"], body["job_id"])
    missing = call(999_999, 999_999)
    huge = call(10**30, 10**30)

    assert theirs.status_code == missing.status_code == huge.status_code == 404
    assert theirs.json() == missing.json() == huge.json()
    assert count(db_session, Document) == 1
    assert carol.get(f"/api/documents/{body['document_id']}/file").status_code == 200


# --- Samples ---


@pytest.mark.parametrize("name", ["bl-1.pdf", "bl-2.pdf", "bl-3-scanned.pdf"])
def test_a_sample_can_be_downloaded_without_a_login(client, name):
    response = client.get(f"/api/samples/{name}")

    assert response.status_code == 200
    assert response.content == (SAMPLES / name).read_bytes()
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == f'attachment; filename="{name}"'


@pytest.mark.parametrize(
    "name",
    [
        "bl-1.expected.json",
        "bl-4.pdf",
        "..%2Fconfig.py",
        "%2E%2E%2Fmodels.py",
        "BL-1.PDF",
        "__init__.py",
        "",
    ],
)
def test_only_the_sample_pdfs_are_served(client, name):
    assert client.get(f"/api/samples/{name}").status_code == 404


def test_a_sample_upload_works_end_to_end(carol, enqueued):
    content = (SAMPLES / "bl-2.pdf").read_bytes()
    body = upload(carol, content, filename="bl-2.pdf").json()

    listed = carol.get("/api/documents").json()
    served = carol.get(f"/api/documents/{body['document_id']}/file").content

    assert [(d["filename"], d["pages"], d["status"]) for d in listed] == [("bl-2.pdf", 2, "queued")]
    assert served == content
