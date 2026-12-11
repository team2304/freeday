"""Count the pages of an uploaded PDF in a child process with limits (D74).

A PDF is untrusted input. pypdf limits each decompressed stream (75 MB by default) but not the
total, so a 700 KB file of many such streams once held an upload for minutes and grew the
server past the host's 512 MB. Here the parsing runs in a separate Python process:
- a wall-clock timeout kills it, so no file can take longer than TIMEOUT_SECONDS;
- per-stream limits are lowered to MAX_STREAM_BYTES (the page tree needs only small streams);
- on Linux its address space is capped, so it cannot take the server's memory;
- at most MAX_AT_ONCE run together, and the child gets no secrets in its environment.
Whatever goes wrong in the child, the answer is the same: not a readable PDF.

Run as a child: python -m app.pdfcheck < file.pdf, prints {"pages": n} or {"encrypted": true}.
"""

import json
import os
import subprocess
import sys
import threading
from io import BytesIO
from pathlib import Path

TIMEOUT_SECONDS = 10
MAX_STREAM_BYTES = 10 * 1024 * 1024
# Address space of the child, Linux only. Two children at once must fit beside the server on
# a 512 MB host; a hostile file peaked at 77 MB in the 10 s it was allowed (Windows, 3.1 fix).
MEMORY_LIMIT_BYTES = 256 * 1024 * 1024
MAX_AT_ONCE = 2

_BACKEND_DIR = Path(__file__).parents[1]
_slots = threading.BoundedSemaphore(MAX_AT_ONCE)


class UnreadablePdf(Exception):
    pass


class EncryptedPdf(Exception):
    pass


# --- In the web process ---


def _child_env() -> dict[str, str]:
    """Only what Python needs to start: never the database URL, JWT secret or API keys."""
    keep = ("SYSTEMROOT", "PATH", "TEMP", "TMP", "LANG")
    return {name: os.environ[name] for name in keep if name in os.environ}


def count_pages(content: bytes) -> int:
    """The number of pages, or UnreadablePdf / EncryptedPdf. Takes at most about
    TIMEOUT_SECONDS, plus waiting for a free slot."""
    with _slots:
        try:
            done = subprocess.run(
                [sys.executable, "-m", "app.pdfcheck"],
                input=content,
                capture_output=True,
                timeout=TIMEOUT_SECONDS,  # the child is killed when it runs out
                cwd=_BACKEND_DIR,
                env=_child_env(),
            )
        except subprocess.TimeoutExpired:
            raise UnreadablePdf from None
    if done.returncode != 0:
        raise UnreadablePdf
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        raise UnreadablePdf from None
    if not isinstance(answer, dict):
        raise UnreadablePdf
    if answer.get("encrypted") is True:
        raise EncryptedPdf
    pages = answer.get("pages")
    if type(pages) is not int or pages < 0:
        raise UnreadablePdf
    return pages


# --- In the child ---


def _read(content: bytes) -> dict:
    from pypdf import PdfReader, apply_configuration

    limits = {
        name: MAX_STREAM_BYTES
        for name in (
            "zlib_maximum_output_length",
            "lzw_maximum_output_length",
            "run_length_maximum_output_length",
            "brotli_maximum_output_length",
            "array_based_stream_maximum_output_length",
            "stream_decoding_work_maximum_length",
        )
    }
    with apply_configuration(**limits):
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            return {"encrypted": True}
        return {"pages": len(reader.pages)}


def _limit_memory() -> None:
    """The child caps itself before reading anything. (Not `preexec_fn`: it is unsafe in a
    threaded parent such as the web server.) Linux only; Windows has no such limit."""
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))


def main() -> int:
    _limit_memory()
    try:
        answer = _read(sys.stdin.buffer.read())
    except Exception:  # pypdf raises many kinds of errors for broken or hostile files
        return 1
    sys.stdout.write(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
