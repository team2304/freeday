# One image: FastAPI serves /api and the built React app, with a Celery worker beside it.
FROM node:26-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

# Dependencies first, so this layer is rebuilt only when they change.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev

COPY backend/alembic.ini backend/start.sh ./
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY --from=frontend /build/dist ./static

ENV PATH="/app/.venv/bin:$PATH" ENVIRONMENT=production STATIC_DIR=/app/static PYTHONUNBUFFERED=1
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
CMD ["bash", "start.sh"]
