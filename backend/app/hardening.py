"""Small protections for a public, 512 MB host: headers, safe errors and size limits."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 64 * 1024
MAX_PAGE_PATH = 1024
MAX_PATH_PART = 255  # the longest file name common file systems accept

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "same-origin",
}


class SecurityHeaders:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(SECURITY_HEADERS)
            await send(message)

        await self.app(scope, receive, send_with_headers)


class HardenedFastAPI(FastAPI):
    def build_middleware_stack(self) -> ASGIApp:
        # Outside everything, so error responses (413, 500) get the headers too.
        return SecurityHeaders(super().build_middleware_stack())


def _encodable(value):
    """A lone surrogate is valid JSON but cannot be written back as UTF-8."""
    if isinstance(value, str):
        return value.encode("utf-8", "replace").decode("utf-8")
    return value


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Say where and why, but never send the submitted values (such as a password) back."""
    detail = [
        {
            "loc": [_encodable(part) for part in error["loc"]],
            "msg": _encodable(error["msg"]),
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse({"detail": detail}, status_code=422)


async def reject_long_page_paths(request: Request, call_next):
    """A file name that is too long makes the static file lookup fail with a 500."""
    path = request.url.path
    if len(path) > MAX_PAGE_PATH or any(len(part) > MAX_PATH_PART for part in path.split("/")):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    return await call_next(request)
