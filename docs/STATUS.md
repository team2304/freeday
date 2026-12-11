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
- Nothing.

## Next
- Task 1.6 (local parts, then deploy).

## Waiting on the user
- Confirm or correct assumptions A1 (time) and A2 (experience) in DECISIONS.
- Install Docker Desktop (needs WSL 2, admin rights, a reboot) before task 1.3.
- Create a public GitHub repository during task 1.2.
- Create Render and Neon accounts before task 1.6; Gemini API key before task 3.3.

## Environment seen on 2026-12-11
- Present: git 2.56 (identity set), Python 3.12.10, uv 0.13, Node 26.13, npm 11, gh 2.104 (logged in)
- Missing: Docker, WSL, psql.

## Blockers
- None for tasks 1.1 and 1.2.
