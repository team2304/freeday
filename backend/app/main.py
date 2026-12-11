from fastapi import APIRouter, FastAPI

from app import auth
from app.config import get_settings
from app.csrf import require_csrf_header

get_settings()  # fail at startup, not on the first login, if the configuration is unsafe

api = APIRouter(prefix="/api")


@api.get("/health")
def health() -> dict[str, str]:
    """Liveness only. Must not touch the database (see SPEC)."""
    return {"status": "ok"}


api.include_router(auth.router)

app = FastAPI(title="FreeDay")
app.middleware("http")(require_csrf_header)
app.include_router(api)
