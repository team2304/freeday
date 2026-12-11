"""CSRF protection: state-changing requests must carry a custom header.

Another site can make a browser send our cookie, but it cannot add a custom header without a CORS
preflight, and this API allows no other origin.
"""

from fastapi import Request
from fastapi.responses import JSONResponse

HEADER = "X-FreeDay-CSRF"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


async def require_csrf_header(request: Request, call_next):
    if request.method not in SAFE_METHODS and not request.headers.get(HEADER):
        return JSONResponse({"detail": f"Missing {HEADER} header."}, status_code=403)
    return await call_next(request)
