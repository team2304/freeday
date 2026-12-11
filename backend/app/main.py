from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException

from app import auth
from app.config import get_settings
from app.csrf import require_csrf_header

api = APIRouter(prefix="/api")


@api.get("/health")
def health() -> dict[str, str]:
    """Liveness only. Must not touch the database (see SPEC)."""
    return {"status": "ok"}


api.include_router(auth.router)


@api.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def unknown_api_path(path: str) -> None:
    """Keep wrong /api addresses from falling through to the React page."""
    raise HTTPException(404, "Not Found")


def create_app(static_dir: str | Path | None) -> FastAPI:
    app = FastAPI(title="FreeDay")
    app.middleware("http")(require_csrf_header)
    app.include_router(api)
    if static_dir:
        # Routes above are matched first; page addresses fall back to index.html.
        app.frontend("/", directory=static_dir)
    return app


# Reading the settings here also stops startup if the configuration is unsafe.
app = create_app(get_settings().static_dir)
