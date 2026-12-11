# FreeDay

Shipment document and demurrage tracker. See `docs/SPEC.md`.

## Run locally (PowerShell, from the repository root)

Database, with Docker:

```
docker compose up -d
```

Database, without Docker or admin rights (Windows; downloads about 370 MB into `.localpg/`):

```
powershell -ExecutionPolicy Bypass -File scripts\pg.ps1 setup
powershell -ExecutionPolicy Bypass -File scripts\pg.ps1 start
powershell -ExecutionPolicy Bypass -File scripts\pg.ps1 stop
```

Then, each server in its own terminal:

```
npm --prefix frontend install
uv run --directory backend python -m alembic upgrade head
uv run --directory backend python -m uvicorn app.main:app --reload
npm --prefix frontend run dev
```

Celery worker (nothing to process until milestone 3). With Docker, `docker compose up -d` already
provides Redis. Without it, run the stand-in in one terminal and the worker in another:

```
uv run --directory backend python ../scripts/dev_redis.py
uv run --directory backend python -m celery -A app.worker worker --pool=solo -l info
```

The stand-in is `fakeredis` serving the Redis protocol from memory. Tasks run, but
`celery inspect` commands get no reply from it. Tests need no Redis.

To stay logged in across API restarts, copy `.env.example` to `.env` and set `JWT_SECRET`
(32 or more characters).

Python tools are run as `python -m <tool>`: Windows Smart App Control can block the
unsigned `.exe` launchers that uv generates.

Tests use their own database (`freeday_test`, created when missing) on the same server.
