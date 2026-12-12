# FreeDay

Shipment document and demurrage tracker. Full behaviour in `docs/SPEC.md`, design choices in
`docs/DECISIONS.md`.

## What it does

Importers pay demurrage when a container stays at the port past its free days. FreeDay shows
which containers are about to start costing money.

1. **Upload a Bill of Lading** (PDF). A Celery worker sends it to an LLM (Gemini, with a fake
   provider for local use and tests) and gets structured fields back: carrier, B/L number,
   vessel, ports, containers.
2. **Review and confirm.** The PDF sits beside editable fields. Deterministic checks (ISO 6346
   container check digit, port code format, duplicates) show as warnings next to the right field.
   Nothing the LLM returns becomes real data until the person confirms. The confirm step creates
   the shipment and its containers in one database transaction.
3. **Dashboard.** Every container gets a status (overdue, at risk, safe, closed, or what data is
   missing), its last free day and the cost so far, from per-carrier/port free-time rules with
   tiered daily rates. Dates are computed in the discharge port's time zone.

Also: add shipments by hand, "Try demo" accounts with seeded data, invite codes for LLM
access, per-account caps, rate limits.

**Stack:** FastAPI, sync SQLAlchemy 2, PostgreSQL, Alembic, Celery and Redis, React, TypeScript,
TanStack Query, Tailwind. About 620 backend tests (pytest) and frontend tests (Vitest).

**Safety:** uploads are checked by content (not by name), page-counted in a time- and
memory-limited child process (protects against decompression bombs), and deduplicated by
sha256. LLM output is schema-validated, the LLM has no tools, and extracted text is always
rendered escaped. Every query is filtered by owner: another user's object is a 404.

**Limits (honest):** not deployed yet; the live Gemini path is built and tested offline only
(the evaluation script runs on the fake provider); dates such as discharge are entered by the
person, not extracted.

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

Celery worker: it runs the extraction job for each uploaded B/L. With Docker,
`docker compose up -d` already provides Redis. Without it, run the stand-in in one terminal and
the worker in another:

```
uv run --directory backend python ../scripts/dev_redis.py
uv run --directory backend python -m celery -A app.worker worker --pool=solo -l info
```

The stand-in is `fakeredis` serving the Redis protocol from memory. Tasks run, but
`celery inspect` commands get no reply from it. Tests need no Redis.

Locally the worker uses the fake provider (`EXTRACTION_PROVIDER=fake`, the default when
`ENVIRONMENT=local`): for the three samples it returns their expected fields (bl-2 with one
wrong check digit, so a warning shows), for any other PDF it finds nothing. Job state lives in
PostgreSQL; the queue only carries job ids. If Redis is down at upload, the job stays `queued`
and the next worker start sends it again: on start the worker puts every `processing` job back
to `queued` and re-sends every queued one. To try a crash, set `FAKE_PROVIDER_DELAY_SECONDS=30`
in the worker's shell, upload a sample, stop the worker while the job is `processing`, and start
it again: the job reaches `needs_review`.

To stay logged in across API restarts, copy `.env.example` to `.env` and set `JWT_SECRET`
(32 or more characters).

Uploading a B/L needs an invite code: set `INVITE_CODES` in `.env` (comma separated, any
text you choose), then redeem one on the Documents page. Demo accounts cannot upload.

Sample B/Ls are in `backend/app/samples/`: three synthetic PDFs, each with the fields an
extraction should find in `<name>.expected.json`. They are made by a script and can be remade:

```
uv run --directory backend python -m scripts.make_samples
```

To measure extraction against them (accuracy per field, warnings, whether the prompt-injection
line in bl-2 changed the carrier, seconds per call):

```
uv run --directory backend python -m scripts.eval                     # fake provider
uv run --directory backend python -m scripts.eval --provider gemini   # 3 live calls, needs GEMINI_API_KEY
```

Live extraction uses Gemini when `EXTRACTION_PROVIDER=gemini` (the default outside local) and
`GEMINI_API_KEY` is set; `GEMINI_MODEL` picks the model. Without a key, upload answers 503 and
shipments can still be added by hand.

Python tools are run as `python -m <tool>`: Windows Smart App Control can block the
unsigned `.exe` launchers that uv generates.

Tests use their own database (`freeday_test`, created when missing) on the same server.
