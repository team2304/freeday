from fastapi import APIRouter, FastAPI

api = APIRouter(prefix="/api")


@api.get("/health")
def health() -> dict[str, str]:
    """Liveness only. Must not touch the database (see SPEC)."""
    return {"status": "ok"}


app = FastAPI(title="FreeDay")
app.include_router(api)
