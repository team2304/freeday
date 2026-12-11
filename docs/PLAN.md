# PLAN

Target: 2027-01-22 (see assumption A1). Hours are estimates. One task at a time.

Every task ends: verify passes, then commit and update STATUS (builder subagents follow the Common block in PROMPTS.md).
Verify commands are PowerShell, run from the project root, one line at a time. Run Python tools as `python -m <tool>` (D19).

**Standard checks** (called "checks" below):
```
uv run --directory backend ruff check .
uv run --directory backend python -m pytest
npm --prefix frontend run lint
npm --prefix frontend run test
npm --prefix frontend run build
```

## Milestones
| M | Dates | Result | Hours |
|---|---|---|---|
| M1 Walking skeleton | Dec 11 to 18 | Login works, deployed, CI green | 14 |
| M2 Manual tracker | Dec 19 to 28 | Demurrage dashboard usable without any LLM | 18 |
| M3 Extraction | Dec 29 to Jan 8 | Upload, extract in Celery, review, confirm | 20 |
| M4 Hardening and users | Jan 9 to 15 | Safe to share; 3 to 5 people have used it | 12 |
| M5 Explain it | Jan 16 to 22 | README, plain-language architecture, video | 8 |

If a milestone slips by more than 3 days, cut inside it (listed per milestone) instead of moving the end date.

## M1: Walking skeleton (prompts in PROMPTS.md)
| Task | Acceptance | Verify | Understand |
|---|---|---|---|
| 1.1 Repo and scaffold | Git repo; backend `/api/health` with test; frontend page that shows health with test; `.gitignore`, `.env.example` | checks; `git log --oneline` | Monorepo layout, dev proxy |
| 1.2 Tooling and CI | Finish-task checklist; automatic formatting that works on Windows; CI workflow | Edit a badly formatted file and see it fixed; checks | Why automation beats an instruction |
| 1.3 Database | Compose with Postgres and Redis; SQLAlchemy, Alembic, `users` migration | `docker compose up -d`; `uv run --directory backend alembic upgrade head`; `alembic downgrade base` then upgrade; checks | Migrations, connection pool |
| 1.4 Auth API (test first) | register, login, logout, me; argon2; httpOnly cookie; CSRF header; tests for bad password, duplicate email, no cookie | checks | Hash vs encrypt, cookie flags, CSRF |
| 1.5 Auth UI | Register and login pages, protected route, error states | checks; manual register, reload, logout | Server state vs client state |
| 1.6 Deploy | Docker image serving API, React build and an idle Celery worker; migrations run at start; live URL | Open URL, register, `/api/health` is 200; note memory use | Image layers, env config, cold start |
| 1.7 Security fixes from review | Items in PROMPTS.md task 1.7, each with a test | checks; login burst stays under 350 MB | Proxy headers, memory-hard hashing |

Cut if late: 1.5 styling. Needs from user: Docker (before 1.3); GitHub repo (1.2); Render and Neon accounts (1.6).

## M2: Manual tracker
| Task | Acceptance | Verify | Understand |
|---|---|---|---|
| 2.1 Demurrage engine (test first) | Pure functions per SPEC; table tests: gate-out on last free day, both `count_from`, tiers, missing data, timezone edge, month and year boundaries | `uv run --directory backend pytest tests/test_demurrage.py -v` | Off-by-one reasoning, pure logic |
| 2.2 Shipments and containers API | CRUD, ISO 6346 check, owner isolation tests | checks | REST status codes, 404 vs 403 |
| 2.3 Rules and tiers API | CRUD, rule resolution order, tier overlap rejected | checks | One-to-many, constraints |
| 2.4 Dashboard API | `/containers` with computed status, filter, sort; no N+1 queries | checks; query-count test | N+1, joins |
| 2.5 UI | Dashboard, shipment form, rules page; urgency visible without relying on colour | checks; manual walkthrough | Forms, query invalidation |
| 2.6 Demo mode | `/auth/demo` creates a seeded throwaway account | Click "Try demo" on the live URL | Seeding, cleanup |
| 2.7 Fixes from the M2 review | Items in PROMPTS.md task 2.7, each with a test; 401 mid-session checked in a real browser | checks; browser walkthrough | Cache vs observers, quotas |

Review is a fresh read-only subagent after every task (D44). Cut if late: tiers (single rate), 2.5 rules page (seeded rules only).

## M3: Extraction
Order (D63): 3.1, 3.2, 3.3, 3.4, 3.5 all run on the fake provider; 3.3b waits for the Gemini key.

| Task | Acceptance | Verify | Understand |
|---|---|---|---|
| 3.1 Samples, upload, invite | 3 synthetic B/L PDFs (one scanned-looking) with expected JSON; upload with all checks in SPEC and D53; sha256 dedupe; invite code grants `can_extract` | checks | Never trust uploads |
| 3.2 Celery pipeline with fake provider | Job states, claim, fencing, retries, backoff, startup requeue (D55); tests for duplicate delivery and crash mid-job | checks; kill the worker mid-job and see recovery | At-least-once delivery, idempotency |
| 3.3 Gemini provider, offline | Schema, versioned prompt, timeout, error mapping, validators (D57, D58); `scripts.eval` reports field accuracy (fake provider now) | `uv run --directory backend python -m scripts.eval` | Structured output, injection, evaluation |
| 3.4 Review screen | Upload screen, PDF beside editable fields, warnings, confirm in one transaction, failed state with retry and manual entry | checks; all samples end to end in a browser | Human in the loop, transactions |
| 3.5 Caps and demo path | Daily and storage caps (D61), demo stored result (D62), deploy settings | checks; demo walkthrough | Quota design |
| 3.3b Live Gemini check | Eval on the real model, error shapes confirmed, prompt tuned if needed | `python -m scripts.eval --provider gemini` | Measuring an LLM |

Needs from user: Gemini API key (3.3b only). Cut if late: scanned sample, retry button.

## M4: Hardening and users
| Task | Acceptance | Verify |
|---|---|---|
| 4.1 Security and failure pass | Rate limits, upload fuzz cases, secrets check, error pages; review findings fixed | checks; `/security-review` |
| 4.2 UX states | Empty, loading, cold start, mobile width, keyboard use | Manual checklist |
| 4.3 Real users | 3 to 5 people use it with sample or redacted files; log in `docs/FEEDBACK.md`; fix top 3 | The log exists with dates and fixes |
| 4.4 End-to-end test | One browser test: demo login to dashboard to review | Passes in CI |

User testing is the one item not to cut: the posting asks for projects others used. Testers should be outside the EEA, UK and Switzerland while on the free LLM tier.

## M5: Explain it
| Task | Acceptance |
|---|---|
| 5.1 README | Problem, screenshot, live link, run locally, limits, honest trade-offs |
| 5.2 `docs/ARCHITECTURE.md` | One page for a non-technical client plus one technical page with a diagram |
| 5.3 Video and interview notes | 2-minute demo video (user records); 10 likely questions answered in the user's own words |
