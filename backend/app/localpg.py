"""Windows without Docker: let psycopg use the libpq.dll of the portable PostgreSQL.

Smart App Control can block the unsigned DLL inside `psycopg-binary`. psycopg then falls back to
its pure-Python mode, which looks for libpq on PATH. Does nothing elsewhere.
"""

import os
import sys
from pathlib import Path

BIN = Path(__file__).resolve().parents[2] / ".localpg" / "dist" / "pgsql" / "bin"


def add_local_libpq() -> None:
    if sys.platform == "win32" and BIN.is_dir():
        os.environ["PATH"] = f"{os.environ.get('PATH', '')}{os.pathsep}{BIN}"
