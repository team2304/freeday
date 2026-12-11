# STATUS

Updated: 2026-12-11

## Done
- Planning: SPEC, PLAN, DECISIONS.
- 1.1 Repo and scaffold: FastAPI health, React health page, checks green, proxy verified (200).
- 1.2 `finish-task` skill, format hook script (demonstrated by piping hook JSON), CI workflow.
- 1.3 PostgreSQL, Alembic, `users` migration, test fixtures; upgrade, downgrade base, upgrade run against portable PostgreSQL 17.12.
  - UNVERIFIED: `docker-compose.yml` has never run (no Docker).
- 1.4 Auth API (register, login, logout, me), argon2, cookie, CSRF header, rate limits; tests first.
- 1.5 Register and login pages, protected dashboard placeholder, logout. Driven in headless Edge against the real API: register, reload stays logged in, logout, wrong password, login.

## In progress
- 1.6 Deploy: local parts written (`Dockerfile`, `.dockerignore`, `backend/start.sh`, `render.yaml`, `app/worker.py`, static file serving).
  - Verified locally: app serving the React build in production mode (browser flow); worker ran a throwaway task against `scripts/dev_redis.py`; `start.sh` exit and SIGTERM handling with a stubbed `python`.
  - UNVERIFIED: the Docker image has never been built; `render.yaml` has never been applied; `start.sh` has never run with the real processes on Linux; memory use on Linux (on Windows: API about 98 MB, idle worker about 82 MB); client address behind Render's proxy.

## Next
- You: the deploy steps below, then finish 1.6 (live checks, memory report, record the URL).
- Then M2, task 2.1 (ask the tech-lead agent for the M2 prompts).

## Deploy steps (yours; type secrets only into the dashboards)
2. Create an empty public GitHub repository, add it as `origin`, push `main`, and check the CI run is green.
3. Neon: create a project in the Singapore region; copy the direct (not pooled) connection string.
4. Render: New > Blueprint, pick the repository. When asked, paste the connection string as `DATABASE_URL`. `JWT_SECRET` is generated. Check every item shows the Free plan; stop if anything asks for payment.
5. Open the URL: `/api/health` is 200, register and log in work, logs show the worker `ready`. Note the memory graph.

## Waiting on the user
- Confirm or correct assumptions A1 (time) and A2 (experience) in DECISIONS.
- Check your git email: it is set to a `.con` address, which looks like a typo for `.com`. All commits so far carry it; fix before pushing if wrong.
- Docker Desktop is optional (it would verify `docker-compose.yml` and the image).
- GitHub repository, Render and Neon accounts (above); Gemini API key before task 3.3.

## Environment seen on 2026-12-11
- Present: git 2.56, Python 3.12.10, uv 0.13, Node 26.13, npm 11, gh 2.104 (logged in)
- Missing: Docker, WSL, psql (a portable PostgreSQL 17 is in `.localpg/`).
- Smart App Control is on: use `python -m <tool>` (D19, D24). The commands in `docs/PLAN.md` still shows the short form for `pytest`, `alembic`, `uvicorn` and `celery`.

## Blockers
- None for M2.
