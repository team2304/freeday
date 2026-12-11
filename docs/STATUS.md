# STATUS

Updated: 2026-12-11 (M2 built; awaiting tech-lead review)

## Done
- Planning: SPEC, PLAN, DECISIONS.
- 1.1 Repo and scaffold. 1.2 `finish-task` skill, format hook script, CI workflow. 1.3 PostgreSQL, Alembic, `users`. 1.4 Auth API. 1.5 Auth UI.
- 1.7 Security fixes (all six review items). 40 concurrent logins: server peak 220 MB (Windows).
- 2.1 Demurrage engine (`app/demurrage.py`).
- 2.2 Shipments and containers API, migration 0002 (ports seed).
- 2.3 Free-time rules API, migration 0003, `pick_rule`.
- 2.4 Dashboard API `GET /api/containers`.
- 2.5 UI: dashboard, shipments, rules, 401 handling. Walked through in headless Chrome at 375 px.
- 2.6 Demo mode: `POST /api/auth/demo`, sample data, Try demo button, banner.
- M2 self-review fix: non-numeric free days are no longer sent as null.
- 1.6 local parts: `Dockerfile`, `.dockerignore`, `backend/start.sh`, `render.yaml`, `app/worker.py`, static file serving.

## M1 review: FAIL (fix with task 1.7)
Checks re-run by the tech-lead, all green: ruff check and format, 46 backend tests, alembic upgrade and check, lint, 10 frontend tests, build.
CSRF, JWT handling, owner of secrets (none in git) and static path traversal held up under probing. Confirmed defects:
1. High: rate limits bypassed by rotating `X-Forwarded-For` (`backend/start.sh`, `app/ratelimit.py`).
2. High: 40 concurrent logins peak at 1054 MB (`app/security.py`), enough to kill the 512 MB host.
3. Medium: a surrogate character in a password gives 500; every 422 echoes the password back.
4. Medium: no request body limit (20 MB accepted).
5. Low: a very long page path gives 500; no basic security headers.

## Unverified
- CI has never run (nothing pushed). Action tags in the workflow do exist.
- Docker image never built; `docker-compose.yml` never run; `render.yaml` never applied; `start.sh` never run with real processes on Linux; Linux memory use; client address behind Render.
- M2 UI was walked through in headless Chrome at 375 px (register, rule, shipment, container, gate-out), not on a deployed host. The 413 response is plain text, which the UI would show as unreachable (no screen sends 64 KB yet).
- Format hook not active and never triggered live (optional).

## In progress
- 1.6 Deploy: waits on the user's accounts; then task 1.6b.

## Next
- Tech-lead review of M2, then M3 prompts. Ideas noted: per-user caps on shipments and containers and on demo data volume (M4); login holds a DB connection while waiting for an argon2 slot; sort `cost` groups by currency.

## Deploy steps (user only; type secrets only into the dashboards). Do 1.7 first.
1. Create an empty public GitHub repository, add it as `origin`, push `main`, check CI is green.
2. Neon: project in Singapore; copy the direct (not pooled) connection string.
3. Render: New > Blueprint, pick the repository, paste the string as `DATABASE_URL`. Every item must show the Free plan; stop if anything asks for payment.
4. `/api/health` is 200, register and log in work, logs show the worker `ready`. Note the memory graph.

## Waiting on the user (none of it blocks 1.7 or M2)
- Git email in all commits ends `.con`, probably a typo for `.com`. Fix before the first push.
- GitHub repository, Neon and Render accounts; Gemini API key before 3.3.
- Confirm assumptions A1 (time) and A2 (experience).
- Optional: Docker Desktop.

## Environment
- Python 3.12.10, uv 0.13, Node 26, gh logged in. No Docker, WSL or psql; portable PostgreSQL 17 in `.localpg/` (`scripts/pg.ps1`).
- Smart App Control is on: use `python -m <tool>` (D19, D24).

## Blockers
- None for 1.7 and M2.
