# Decisions

## Assumptions (not confirmed by the user)
**A1. Time.** **Assumption:** applications go out about 6 weeks from 2026-12-11 (target 2027-01-22), with 10 to 15 hours a week (about 70 hours).
If only 2 to 3 weeks: do M1, M3 reduced to upload, extract, confirm, and a short README; drop tiered rates, retries UI and user testing. If 10+ weeks: add the stretch list.

**A2. Experience.** **Assumption:** comfortable with Python and basic React; little real use of FastAPI, SQLAlchemy, Celery, Docker or CI; none with Neo4j or RabbitMQ.
If stronger: shorten M1 and M2 and pull M4 earlier. If weaker (no React or SQL yet): add a week to M2 and cut tiered rates.

**A3.** The user is 18 or older (required by the Gemini API terms).

## Product and design
| # | Decision | Reason |
|---|---|---|
| D1 | Keep the demurrage tracker direction | Hits LLM, Celery, SQL, logistics domain and failure handling with one small app |
| D2 | Demurrage only, calendar days | One clock done correctly beats three done loosely |
| D3 | Free days come from user-entered rules; discharge date is typed by the user | A B/L does not carry them; inventing them would be wrong |
| D4 | Human confirms every extraction | LLM output is untrusted; also the best interview story |
| D5 | A manual tracker ships before any LLM work | Useful on its own and de-risks the demo |
| D6 | No Neo4j | No graph question in the product; Aura Free also pauses after 72 h idle. Revisit only for a real multi-hop need |
| D7 | Redis protocol, not RabbitMQ | One fewer service; Celery code stays portable |

## Stack
| # | Decision | Reason |
|---|---|---|
| D8 | Python 3.12, uv, FastAPI, sync SQLAlchemy 2, psycopg 3, Alembic, pytest, ruff | Sync code is the same in API and Celery and easier to explain |
| D9 | React, TypeScript, Vite, React Router, TanStack Query, Tailwind, Vitest; npm | Common, little ceremony, polling is built in |
| D10 | One Docker image: FastAPI serves the React build and runs the Celery worker beside it | Render has no free background worker; same origin means no CORS |
| D11 | Celery `--pool=solo` | Fits 512 MB and runs on Windows. Solo pool has no task time limits, so set HTTP timeouts on the LLM client |
| D12 | PDFs stored in PostgreSQL (max 2 MB) | Free hosts have an ephemeral disk; R2 appears to need a card |
| D13 | No Celery beat or scheduled work | The free service sleeps; status is computed on read |
| D14 | Gemini Flash-Lite, model id from env (`gemini-3.5-flash-lite` to start); a fake provider for tests | Free, reads PDFs directly including scans. Groq not built as fallback |
| D15 | Live extraction only for invited accounts; demo uses a stored result | Protects quota; Gemini unpaid terms bar personal data and require paid use for apps offered to EEA, UK or Swiss users |
| D16 | Local Postgres and Redis through Docker Compose | Standard, matches CI. Fallback: native PostgreSQL plus a Windows Redis-compatible server |
| D17 | Developer tool configuration stays out of the repository | The repository is about the product; each developer keeps their own setup |
| D18 | A short finish-task checklist and automatic formatting; nothing more until a procedure repeats | Each earns its place |

## Free tiers, checked 2026-12-11
| Service | Use | What was found | Source | Confidence |
|---|---|---|---|---|
| Render web service | App | 750 h/month, sleeps after 15 min, about 1 min wake, disk is lost, no free background worker | https://render.com/docs/free | Official page |
| Render Key Value | Queue | Free, one per workspace, not persisted | same | Official page |
| Render Postgres | Not used | Expires after 30 days | same | Official page |
| Neon | Database | 100 projects, 1 GB per project, 100 CU-hours/month, sleeps after 5 min | https://neon.com/docs/introduction/plans | Official page |
| Gemini API | Extraction | Flash-Lite free of charge; free content used to improve products; human review possible | https://aistudio.google.com/docs/pricing and /docs/terms | Official. **Daily request limit NOT verified** (third parties say about 500 for Flash-Lite, 20 for Flash). Check AI Studio |
| GitHub Actions | CI | Free on public repositories | https://docs.github.com/en/billing/concepts/product-billing/github-actions | Official page |
| Docker Desktop | Local only | Free for personal use and education | https://docs.docker.com/subscription/desktop-license/ | Official page |
| Upstash | Not used | 500K commands/month; Celery polls continuously | https://upstash.com/docs/redis/integrations/celery | Official page |
| Hugging Face Docker Spaces | Not used | Now need a paid plan | https://huggingface.co/docs/hub/spaces-overview | Official page |
| Groq | Not used | Current docs table shows 1K requests/day; blogs claim a cut to 100 from 2026-12-14 | https://console.groq.com/docs/rate-limits | **Cut NOT verified** |

Not verified: whether Render asks for a card at signup; the Gemini daily limit; whether Docker Desktop installs cleanly on this machine's Windows build (26300, Home Single Language); memory use of API plus worker in 512 MB (measure in M1.6 and M3).

If Render stops fitting: keep Neon, and run the worker on the developer machine for the demo video. If Gemini limits are too small: demo mode and manual entry still work.

## Change log
- 2026-12-11: initial plan.
- 2026-12-11 (M2 review): Gemini pricing page re-checked: `gemini-3.5-flash-lite` still free; the rate-limit page no longer lists Flash-Lite limits (AI Studio only). Docs now show `client.interactions.create` as well as the older call, so builders must read the installed SDK's docs.

## Build decisions (made by the build session, 2026-12-11, without user review)
| # | Decision | Reason |
|---|---|---|
| D19 | Run Python tools as `python -m <tool>` (pytest, uvicorn, alembic, celery); `ruff` works directly | Smart App Control on this machine blocks uv's unsigned `.exe` launchers (os error 4551). Changing that setting is a machine-wide choice we do not make |
| D20 | ESLint plus Prettier, not the template's oxlint; TypeScript pinned to 6.0 | PLAN asks for ESLint; typescript-eslint does not support TypeScript 7 yet |
| D21 | `httpx2` for FastAPI's TestClient | Starlette deprecates `httpx` for the test client |
| D22 | Formatting on save is optional and local; CI enforces lint and formatting | Editor setup differs per developer; CI is the one shared gate |
| D23 | Without Docker, use EDB's PostgreSQL 17 binaries zip in `.localpg/`, run by `scripts/pg.ps1` (checksum pinned; extends D16). `docker-compose.yml` stays | Official, signed by EnterpriseDB, no admin rights |
| D24 | SQLAlchemy 2.0, not 2.1; on Windows psycopg may run in pure-Python mode against the portable `libpq.dll` | Smart App Control blocks the unsigned compiled extensions of SQLAlchemy 2.1 and `psycopg-binary`. 2.0 falls back to pure Python by itself. Linux (CI, deploy) uses the compiled versions |
| D25 | Tests create and migrate `freeday_test` themselves and roll back each test | Same behaviour with compose, the portable server and CI, with no init scripts |
| D26 | Libraries: `argon2-cffi`, `PyJWT`, `limits`, `email-validator` | Maintained, small, easy to explain |
| D27 | Session: HS256 JWT, 7 days, cookie `session`. Logout clears the cookie; tokens are not revocable server-side | No session table needed. A stolen token stays valid until it expires |
| D28 | `JWT_SECRET` (min 32 chars) required unless `ENVIRONMENT=local`; local without it gets a random key per process | No known default key. Set it in `.env` to stay logged in across restarts |
| D29 | CSRF: every POST, PUT, PATCH, DELETE needs header `X-FreeDay-CSRF`, enforced by middleware; no CORS | New routes are protected without anyone remembering to |
| D30 | Passwords 10 to 128 characters; email stored lowercase; duplicate registration answers 409 | Without email verification, hiding that an account exists is not practical; the rate limit slows probing |
| D31 | Rate limits in memory: login 10/min per email and 20/min per address, register 5/hour per address | One process. Revisit in M4: behind a proxy the address may be spoofable, and the per-email limit lets someone lock a user out for a minute |
| D32 | The health indicator from 1.1 moved to the login and register pages | It shows whether the sleeping free service has woken up |
| D33 | Local Redis without Docker: `scripts/dev_redis.py` (`fakeredis[lua]` TCP server) | A pip dev dependency, no install or admin rights; official Redis has no native Windows build. `celery inspect` does not work against it |
| D34 | FastAPI's `app.frontend()` serves the React build when `STATIC_DIR` is set; unknown `/api` paths stay JSON 404 | Built in, includes the SPA fallback |
| D35 | Render region Singapore, `autoDeployTrigger: checksPass`, queue policy `noeviction` | Near the user; no deploy on a red build; a queue must not drop jobs silently |
| D36 | Uvicorn trusts `X-Forwarded-For` from the proxy (`--forwarded-allow-ips='*'`) | Without it all visitors share one rate-limit address. The header can be spoofed; see D31 |

## Tech-lead decisions (M1 review, 2026-12-11)
| # | Decision | Reason |
|---|---|---|
| D37 | Replaces D36: the rate-limit address comes from the header named by `CLIENT_IP_HEADER` (`CF-Connecting-IP` on Render), never `X-Forwarded-For` | Uvicorn with `*` takes the client-chosen first entry; bypass confirmed. Render behaviour is known from [community reports](https://github.com/johnbeynon/header-test), not official docs, so check it live (1.6b) |
| D38 | At most 2 argon2 operations at once | 40 concurrent logins peaked at 1054 MB; the host has 512 MB |
| D39 | A free-days override replaces only free days; without a matching rule the status stays `needs_rule`. Unknown results are null; closed containers have no days left | Rates and `count_from` only exist on rules |
| D40 | Tiers start at day 1, are contiguous, and the last is open-ended | Every chargeable day has exactly one rate |
| D41 | M2 shows a source only for free days; extracted-versus-user sources arrive with M3. Unknown or missing discharge port uses UTC and says so | All M2 values are typed by the user |
| D42 | Manual entry rejects a bad ISO 6346 number; carrier, port, equipment and numbers are stored upper-case; port, equipment-only rules are not allowed | Exact matching for rule choice; LLM output still only warns (M3) |
| D43 | Demo accounts older than 7 days are deleted when a new demo is created | No scheduler (D13); the session has expired by then |
| D44 | Builders are subagents run by an orchestrator using `docs/PROMPTS.md`; review is a fresh read-only subagent prompted from the same file, replacing the `reviewer` agent file in D18 | The user wants no involvement; no configuration change needed |

## Build decisions, task 1.7 and M2 (made without user review)
| # | Decision | Reason |
|---|---|---|
| D45 | Page paths over 1024 characters, or with a part over 255, are 404 before the file lookup. Security headers wrap the whole middleware stack | The lookup raised 500 on Windows; 413 and 500 responses must carry the headers too |
| D46 | The demo seeds two carrier rules and no default rule; a third carrier has none, so all six statuses show | PROMPTS asks for a default rule and every status; with a default rule `needs_rule` can never appear. Showing every status wins |
| D47 | Ids beyond 32 bits are a 404, not a 500; dates are limited to 2000-2100; text rejects control characters and lone surrogates | Postgres raises on an out-of-range integer, on NUL, and date arithmetic can overflow |
| D48 | Dashboard cost sort groups by currency (alphabetical), then amount descending, unknown last | Currencies are never converted or compared |

## Tech-lead decisions (review of 1.7 and M2, 2026-12-11)
| # | Decision | Reason |
|---|---|---|
| D49 | A gate-out date later than today in `Pacific/Kiritimati` (UTC+14, the first place a day starts) is rejected. Discharge dates may be in the future | A gate-out records an event that happened. A future one showed `closed` with an invented cost and sank the container to the bottom of the list |
| D50 | Amends D42: container numbers drop spaces and hyphens before the checks (`CSQU 305438-3` becomes `CSQU3054383`). The same normaliser is used for extracted numbers | This is how numbers are printed on boxes and B/Ls; the old 422 said "at most 11 characters" |
| D51 | Per-account caps: 200 shipments, 1000 containers, 50 rules (20 documents from M3). Over a cap answers 409 with a message | Anyone can get a demo account without signing up. 20,000 containers made one dashboard call take 5.9 s locally and 4 parallel calls added 150 MB |
| D52 | The demo daily total (100) is counted from `users` in the database, not in memory; the per-address limit stays in memory. The demo password hash is made before any database work | The free host restarts after every sleep, which reset the in-memory counter. Waiting for an argon2 slot should not hold row locks |
| D53 | Uploads: `python-multipart` and `pypdf` (pure Python). File at most 2 MiB, starts with `%PDF-`, parses, not encrypted, 1 to 3 pages; route body limit 2 MiB + 64 KiB. Every 413 is JSON. The stored filename is cleaned; the file is served inline as `application/pdf` under a fixed name | Never trust the extension or the name. The browser's own PDF viewer shows it; no PDF library in the frontend |
| D54 | Upload needs `can_extract`. Invite codes come from env `INVITE_CODES` (comma separated, compared in constant time); `POST /api/auth/invite` grants it to a non-demo account; 5 tries per hour per address | Protects the free LLM quota (D15). Built with upload (3.1) so every later task can be tried locally |
| D55 | Job pipeline. Upload commits document and job first, then enqueues. The task claims with one conditional UPDATE (`queued`, or `processing` claimed over 10 minutes ago) that adds 1 to `attempts`; results are written only `WHERE status='processing' AND attempts=<my attempt>` (fencing). `acks_late` and `task_reject_on_worker_lost` on. At worker start, every `processing` job goes back to `queued` and all `queued` jobs are re-enqueued: with one solo worker (D10, D11) none can be running. Transient errors (429, 5xx, timeout) retry after 30, 60, 120 s; 4 attempts in all. Invalid output retries once. Daily quota exhausted fails at once | At-least-once delivery made safe by the database, not by the queue. The single-worker shortcut is stated so it is revisited if a second worker is ever added |
| D56 | A manual retry creates a new job for the same document; the failed job stays as history | Daily caps simply count jobs; no state is overwritten |
| D57 | Provider is chosen by `EXTRACTION_PROVIDER` (`fake` or `gemini`). `fake` is refused unless `ENVIRONMENT=local`. With `gemini` and no `GEMINI_API_KEY`, upload answers 503 "live extraction is not available"; demo and manual entry still work. Official `google-genai` SDK with its own retries off, 60 s timeout, model from `GEMINI_MODEL` (default `gemini-3.5-flash-lite`, listed free on the pricing page 2026-12-11). The API ignores `maxLength`, so lengths are checked by our own Pydantic model | Fake data must never reach a real user. Celery owns retries. The Flash-Lite daily request limit is only shown inside AI Studio: still **not verified** |
| D58 | Extraction fields: bl_number, carrier, vessel, voyage, pol_code, pod_code, containers (number, iso_type); every one nullable. Prompt version is a constant stored with each result. Warnings, never errors: ISO 6346 check, port code format, port not in `ports` (UTC will be used), duplicate container, carrier or B/L missing | The B/L carries no free days or discharge date (D3). The human decides; the confirm route applies the manual-entry rules |
| D59 | Provenance is per shipment: `documents.shipment_id` is set on confirm and the shipment page says it came from a reviewed B/L. No field-level source columns; dates are never extracted in M3 | Replaces the M3 part of D41. Every extracted field is reviewed before it exists |
| D60 | Samples are synthetic, in `backend/app/samples/` (copied into the image) with an `.expected.json` each, made by a dev-only `fpdf2` script. If the image library needed for the scanned-looking sample is blocked by Smart App Control, that sample is cut (PLAN allows it) | Demo seeding needs them at run time. No real documents in the repository |
| D61 | Daily caps counted in the database over the last 24 hours: 10 jobs per user, 50 in total; 20 uploads per hour per user in memory; stored PDFs limited to 300 MB in total (503 when full) | Far below the reported Flash-Lite limit (about 500 a day, unverified) and inside Neon's 1 GB |
| D62 | Demo accounts get one sample document with a job in `needs_review` and a stored result (model `stored-sample`), labelled as stored; demo upload is refused | Reviewers see the whole flow without a live LLM call (D15) |
| D63 | Builder order for M3: 2.7, 3.1, 3.2, 3.3 (provider built and tested offline), 3.4, 3.5; 3.3b (live Gemini check) waits for the key | No Gemini key yet. Everything except the live check runs on the fake provider |

## Build decisions, task 2.7 (made without user review)
| # | Decision | Reason |
|---|---|---|
| D64 | A non-JSON answer with 502, 503 or 504 still says "Cannot reach the server."; any other non-JSON error says "The server answered with an error (<status>)." | A proxy sends those three itself while the app is down or waking up; the existing test for an unreachable server uses a plain-text 502 and keeps its meaning |
| D65 | Plain-text 413s are rewritten to JSON `{"detail": "Content Too Large"}` by an ASGI wrapper just inside the security headers | Starlette's body limit replaces whatever response the app started with a plain-text 413 when Content-Length is over the limit. The limit is per route (uploads allow more, D53), so it cannot be checked once at the edge |
| D66 | The demo total check runs after the password hash (D52: hash before any database work). A refused demo request therefore still costs one hash, bounded by 10/hour per address and the two argon2 slots. Retry-After is the time until the oldest counted demo account is 24 hours old | Holding a pooled connection while waiting for an argon2 slot is the problem D52 avoids |
| D67 | On a 401 the user is set to null in place first, then every other query is removed. The page being left may send its request once more while it unmounts (two calls seen in tests, no loop) | Removing the "me" query first left the route guard watching a removed query: the M2 "Loading…" bug |
| D68 | Of the gate-out checks, "in the future" is reported first | It is about the date itself; the other two compare it with the discharge date |

## Build decisions, task 3.1 (made without user review)
| # | Decision | Reason |
|---|---|---|
| D69 | The upload route takes the `Request` and parses the form itself (through `anyio.from_thread`), after the login, invite, rate-limit and cap checks. It ends the database transaction before reading the body | FastAPI reads a `File` parameter before any check runs; a slow upload should not hold a pooled connection |
| D70 | Upload order: login, invite (403), 20/hour per user (429), 20-document cap (409), size (413), `%PDF-` (422), pypdf opens it (422), not encrypted (422, any encryption, even owner-only), 1 to 3 pages (422), then dedupe. At the cap, re-sending a stored file is 409 too | The task's order; the cap is checked before the file is read |
| D71 | A missing `file` part is 422 on `file`. Two file parts, or any other form field, is Starlette's 400 ("Too many files…"). Two uploads of the same file at once end as one document: the second hits the unique constraint and answers with the first | "At most one file part" with the framework's own limits; the race needs no lock |
| D72 | Invite codes: 1 to 100 characters, compared as UTF-8 bytes with `compare_digest` against every code; reusable; hidden from the settings repr. A demo account is refused before the rate limit counts. With no codes set, every code is wrong | `compare_digest` raises on non-ASCII text; a reviewer may redeem the same code from several accounts |
| D73 | Samples: Pillow was not blocked, so bl-3-scanned exists (100 dpi grey JPEG, rotated 1.3 degrees, Pillow's bundled font). Port of loading for bl-3 is KRPUS, not in the `ports` seed (only the discharge port sets the time zone). `/api/samples/{name}` sends them as attachments | Reproducible on any machine; byte-identical on a second run, checked by a test |
| D74 | Page counting of an upload runs in a child Python process (`app/pdfcheck.py`): 10 s wall-clock timeout (killed), pypdf per-stream limits lowered to 10 MB, address space 256 MB on Linux, at most 2 at once, no secrets in its environment. Any failure, timeout included, is 422 "Not a readable PDF." Invalid output is retried once per job, counted in `extraction_jobs.invalid_outputs` | 3.1 review: pypdf limits each stream (75 MB) but not the total; a 715 KB file of ten such streams held an upload 2.5 min and took the server to 759 MB on a 512 MB host. A child can be killed; a thread cannot. About 0.5 s per upload, which is rate limited. The 3.2 review found invalid, timeout, invalid retried twice |
