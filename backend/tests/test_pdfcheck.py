"""Counting the pages of an untrusted PDF in a child process with limits (3.1 review fix)."""

import subprocess
import threading
import time
import zlib
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter

from app import pdfcheck

SAMPLES = Path(__file__).parents[1] / "app" / "samples"
MiB = 1024 * 1024


def pdf(pages: int = 1, password: str | None = None) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if password:
        writer.encrypt(user_password=password, algorithm="RC4-128")
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def bomb(streams: int, megabytes: int) -> bytes:
    """A one-page PDF whose page tree also points at `streams` empty /Pages nodes, each stored
    in its own object stream padded to `megabytes` MB: tiny on disk, huge when decompressed.
    The shape the 3.1 review used (10 streams of 70 MB in 715 KB)."""
    out = BytesIO()
    out.write(b"%PDF-1.7\n")
    offsets = {1: out.tell()}
    out.write(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(streams))
    offsets[2] = out.tell()
    out.write(f"2 0 obj\n<< /Type /Pages /Kids [3 0 R {kids}] /Count 1 >>\nendobj\n".encode())
    offsets[3] = out.tell()
    out.write(b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>\nendobj\n")
    padding = b" " * (megabytes * MiB)
    for i in range(streams):
        node, stream = 4 + 2 * i, 5 + 2 * i
        header = f"{node} 0 ".encode()
        packed = zlib.compress(
            header + padding + b"<< /Type /Pages /Parent 2 0 R /Kids [] /Count 0 >>", 9
        )
        offsets[stream] = out.tell()
        out.write(
            f"{stream} 0 obj\n<< /Type /ObjStm /N 1 /First {len(header) + len(padding)} "
            f"/Filter /FlateDecode /Length {len(packed)} >>\nstream\n".encode()
            + packed
            + b"\nendstream\nendobj\n"
        )
    xref_number = 4 + 2 * streams
    xref_offset = out.tell()

    def row(kind: int, a: int, b: int) -> bytes:
        return bytes([kind]) + a.to_bytes(4, "big") + b.to_bytes(2, "big")

    rows = [row(0, 0, 65535), row(1, offsets[1], 0), row(1, offsets[2], 0), row(1, offsets[3], 0)]
    for i in range(streams):
        rows += [row(2, 5 + 2 * i, 0), row(1, offsets[5 + 2 * i], 0)]
    rows.append(row(1, xref_offset, 0))
    table = zlib.compress(b"".join(rows))
    out.write(
        f"{xref_number} 0 obj\n<< /Type /XRef /Size {xref_number + 1} /W [1 4 2] /Root 1 0 R "
        f"/Filter /FlateDecode /Length {len(table)} >>\nstream\n".encode()
        + table
        + b"\nendstream\nendobj\n"
    )
    out.write(f"startxref\n{xref_offset}\n%%EOF\n".encode())
    return out.getvalue()


# --- Ordinary files ---


@pytest.mark.parametrize("name, pages", [("bl-1", 1), ("bl-2", 2), ("bl-3-scanned", 1)])
def test_the_samples_are_counted(name, pages):
    assert pdfcheck.count_pages((SAMPLES / f"{name}.pdf").read_bytes()) == pages


@pytest.mark.parametrize("pages", [0, 1, 4])
def test_any_page_count_is_returned_for_the_caller_to_judge(pages):
    assert pdfcheck.count_pages(pdf(pages)) == pages


@pytest.mark.parametrize("content", [b"%PDF-1.7\nnot really", pdf()[:300], b""])
def test_a_broken_file_is_unreadable(content):
    with pytest.raises(pdfcheck.UnreadablePdf):
        pdfcheck.count_pages(content)


def test_an_encrypted_file_is_reported_as_such():
    with pytest.raises(pdfcheck.EncryptedPdf):
        pdfcheck.count_pages(pdf(password="secret"))


# --- Hostile files (the 3.1 review) ---


def test_one_stream_over_the_per_stream_limit_is_refused_at_once():
    content = bomb(streams=1, megabytes=pdfcheck.MAX_STREAM_BYTES // MiB + 2)
    start = time.monotonic()

    with pytest.raises(pdfcheck.UnreadablePdf):
        pdfcheck.count_pages(content)
    assert time.monotonic() - start < pdfcheck.TIMEOUT_SECONDS


def test_many_streams_under_the_limit_are_stopped_by_the_timeout(monkeypatch):
    monkeypatch.setattr(pdfcheck, "TIMEOUT_SECONDS", 1)
    content = bomb(streams=8, megabytes=pdfcheck.MAX_STREAM_BYTES // MiB - 1)
    assert len(content) < 2 * MiB  # it would pass the upload size check
    start = time.monotonic()

    with pytest.raises(pdfcheck.UnreadablePdf):
        pdfcheck.count_pages(content)
    # Killed at the timeout; a few seconds allowed for starting and stopping the child.
    assert time.monotonic() - start < 6


def test_the_reviewers_file_is_refused_quickly():
    """10 streams of 70 MB: each over our per-stream limit, so the first one stops it."""
    content = bomb(streams=10, megabytes=70)
    start = time.monotonic()

    with pytest.raises(pdfcheck.UnreadablePdf):
        pdfcheck.count_pages(content)
    assert time.monotonic() - start < pdfcheck.TIMEOUT_SECONDS


# --- The child process ---


def test_the_child_gets_no_secrets_from_the_environment(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "x" * 40)
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    seen = {}
    real_run = subprocess.run

    def spy(*args, **kwargs):
        seen.update(kwargs)
        return real_run(*args, **kwargs)

    monkeypatch.setattr(pdfcheck.subprocess, "run", spy)

    assert pdfcheck.count_pages(pdf()) == 1
    assert "JWT_SECRET" not in seen["env"] and "GEMINI_API_KEY" not in seen["env"]
    assert seen["timeout"] == pdfcheck.TIMEOUT_SECONDS


def test_at_most_two_files_are_checked_at_once(monkeypatch):
    running, peak, lock = 0, 0, threading.Lock()

    def slow_run(*args, **kwargs):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.2)
        with lock:
            running -= 1
        return subprocess.CompletedProcess(args, 0, stdout=b'{"pages": 1}', stderr=b"")

    monkeypatch.setattr(pdfcheck.subprocess, "run", slow_run)
    threads = [threading.Thread(target=pdfcheck.count_pages, args=(b"%PDF-",)) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert peak == pdfcheck.MAX_AT_ONCE == 2


@pytest.mark.parametrize(
    "returncode, stdout",
    [(1, b""), (0, b"garbage"), (0, b'{"pages": "many"}'), (0, b'{"pages": -1}'), (-9, b"")],
)
def test_anything_unexpected_from_the_child_is_unreadable(monkeypatch, returncode, stdout):
    monkeypatch.setattr(
        pdfcheck.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a, returncode, stdout=stdout, stderr=b""),
    )

    with pytest.raises(pdfcheck.UnreadablePdf):
        pdfcheck.count_pages(b"%PDF-")
