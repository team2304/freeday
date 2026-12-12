# STATUS

Updated: 2026-12-12 (task 3.4 built)

## Done
- Planning: SPEC, PLAN, DECISIONS.
- M1: 1.1 to 1.5; 1.6 local parts (`Dockerfile`, `start.sh`, `render.yaml`, Celery app, static serving); 1.7 security fixes.
- M2 built: 2.1 engine, 2.2 shipments and containers, 2.3 rules, 2.4 dashboard API, 2.5 UI, 2.6 demo mode.
- 2.7 Fixes from the M2 review, all six items, each with tests (D64 to D68). Review: PASS 2026-12-12.
  - 401 mid-session: `queryClient.ts` sets the user to null before removing the other queries. Browser repro in headless Chrome (built app, uvicorn `--no-proxy-headers`, at 1280 and 375 px): Try demo, logout behind the app's back, click Rules: login page after about 130 ms, no old email, no "Loading…", still there 2 s later; Try demo again and Log out work. The same script against a build of the old `queryClient.ts` stayed on /rules with the old email.
  - Gate-out later than today in `Pacific/Kiritimati` is 422 on create and on PATCH after merging (D49). Container numbers drop spaces and hyphens (`app.fields.normalize_container_number`, D50). Caps in `app/caps.py`: 200 shipments, 1000 containers, 50 rules, 409 (D51). Demo daily total counted in `users` over 24 hours, 429 with Retry-After; hash first (D52, D66). Every 413 is JSON (D65). Non-JSON errors show the status (D64). Tier errors name the tier and mark the input.
  - Checked live: `csqu 305438-3` stored as CSQU3054383; gate-out of Kiritimati's tomorrow 422, its today 201; 70 KB POST to an API route and to a page address both 413 JSON with headers; a bad Tier 2 rate shows "Tier 2: Input should be a valid decimal" with that input marked.
- 3.1 Samples, upload and invite codes (D69 to D73). Review: FAIL 2026-12-12 (decompression bomb, see "Review of 2.7, 3.1, 3.2, 3.3"); fixed in 3.1b.
  - `backend/scripts/make_samples.py` (fpdf2, Pillow; dev only) writes `backend/app/samples/`: bl-1 (1 page, 2 containers, INNSA), bl-2 (2 pages, table split, `TGHU 123456 7`, the "NOTE TO AI" line, SGSIN), bl-3-scanned (image only, rotated, USLAX), each with `.expected.json`; all under 41 KB.
  - Migration 0004 (`documents`, `extraction_jobs`). Routes: POST/GET `/api/documents`, GET `/api/documents/{id}/file`, DELETE `/api/documents/{id}`, GET `/api/jobs/{id}`, GET `/api/samples/{name}`, POST `/api/auth/invite`. `app.jobs.enqueue` is a no-op until 3.2.
- 3.2 Celery pipeline with the fake provider (D55 to D58). Review: PASS 2026-12-12.
  - Migration 0005 `extractions`. Package `app/extraction`: schema (every field nullable, 20 containers, length limits), `validate` warnings, errors and their plain messages, `FakeProvider` (samples by sha256; bl-2 gets one wrong check digit and "TGHU 123456 7" as printed), `get_provider`, `PROMPT_VERSION = "bl-v1"`. Settings `EXTRACTION_PROVIDER` (fake refused outside local) and `FAKE_PROVIDER_DELAY_SECONDS`. `app.fields._clean` is now public as `clean_text`.
  - `app/jobs.py`: claim (one conditional UPDATE), fenced writes, retries 30/60/120 s, invalid output once, quota at once, internal with traceback, requeue on `worker_ready`, `enqueue` sends only the id and logs if Redis is down. GET `/api/jobs/{id}` adds `message`, `model`, `prompt_version`, `fields`, `warnings`. Tests never reach Redis (autouse `no_queue` fixture in conftest).
  - Crash drill (fakeredis, uvicorn on 8077, worker with `FAKE_PROVIDER_DELAY_SECONDS=30`): uploaded bl-1, killed the worker 5 s into `processing` (job stayed `processing`, attempts 1), restarted it: `ready`, the job was re-sent at once and reached `needs_review` with attempts 2 and the bl-1 fields 30 s later. Worker peak working set 94 MB. With Redis stopped, an upload still answered 202, logged "Could not put job 2 on the queue; it stays queued." and the job stayed `queued`; but the request took 10.8 s (see Next).
- 3.3 Gemini provider and evaluation, offline (D14, D57). No live call made. Review: PASS 2026-12-12.
  - `google-genai` 3.9.0. Its README calls `client.interactions.create` the current interface and `models.generate_content` legacy, so the provider uses Interactions: PDF inline as a `document` part (base64), `response_format` with our JSON schema, `store=False`, `automatic_continuation=False`, temperature 0, no tools. Client `HttpOptions(timeout=60000 ms, retry_options attempts=1)`; per call `timeout=60`.
  - `app/extraction/gemini.py` maps SDK errors: 429 with "PerDay" in the body is `QuotaExhausted`, other 429 `rate_limited`, 408 and client timeout `timeout`, 5xx and lost connection `provider_error`, unreadable reply or anything not our schema `InvalidOutput`, other 4xx (400, 401, 403, 404) new `ProviderConfig` (job fails at once as `provider_config`, logged with the status only). Error shapes are in a comment marked "unverified until 3.3b".
  - `app/extraction/prompt.py`: `PROMPT_VERSION = "bl-v1"`, prompt and schema. Settings `GEMINI_API_KEY` (SecretStr), `GEMINI_MODEL`. Gemini without a key: upload 503 "Live extraction is not available right now. You can add shipments by hand.", nothing created; a worker job fails as `provider_config`.
  - `scripts/eval.py`: fake gives 27/28, the only miss the planted bl-2 number (warning shown), injection did not change the carrier; `--provider gemini` without a key exits 2 with a message.
  - Checked offline: the real SDK client sent our request to a closed local port (never Google) with 1 attempt and the set timeout; it got past the SDK's request validation and failed at the connection, mapped to `Transient("provider_error")`.
  - The SDK is slow to import here (16 to 70 s cold, against 20 s for `import fastapi` on the same busy machine), so it is imported only when the worker builds a real client. The suite took 259 s once on a cold cache (75 s before).
- 3.1b Fixes from the reviews of 3.1 to 3.3 (D74). Review: pending.
  - Decompression bomb: `app/pdfcheck.py` counts pages in a child Python process (`python -m app.pdfcheck`, PDF on stdin): 10 s timeout then killed, pypdf per-stream limits 10 MB, RLIMIT_AS 256 MB set by the child itself on Linux (not `preexec_fn`, unsafe in a threaded server), at most 2 at once, environment without secrets. Measured: one 12 MB stream 422 in 0.7 s; 8 x 9 MB, 28 x 9 MB and 200 x 1 MB each killed at 10.0 s with the child peaking at 77 MB. Live on uvicorn: the reviewer's 715 KB file (10 x 70 MB) 422 in 0.66 s, server peak 158 MB (was 2.5+ min and 759 MB); bl-3 still 202. A child costs about 0.55 s per upload here.
  - Invalid output retried once per job: migration 0006 adds `extraction_jobs.invalid_outputs`, incremented in the same fenced update; invalid, timeout, invalid now fails at attempt 3; timeout, invalid still gets its retry.
  - Eval: container numbers score found / (expected + invented) with counts, so invented and repeated numbers lower it; fake is now 27/29 (bl-2 3/5).
  - Tests that the real `genai.Client` gets the 60 s timeout and 1 attempt (checked by removing `http_options`: the test fails), and that the client is built once.
  - Checked live (uvicorn, `INVITE_CODES` set in the shell): 403 before the invite, wrong code 400, right code 200; the three samples 202, the same file again `duplicate: true`; the list newest first without bytes; the file served inline as `document.pdf`, `private, no-store`, bytes identical; 3 MiB body 413 JSON; a 2 MiB + 1 byte file 413 "The file is larger than 2 MB."; a PNG named `.pdf` 422; two files 400; samples without login 200, traversal and `.json` 404. Server peak working set 155 MB.

- 3.4 Upload, status and review screens. Review: pending (built fast for a submission deadline).
  - Backend: POST `/api/jobs/{id}/confirm` (only from needs_review, row locked `FOR UPDATE`; shipment, containers, `documents.shipment_id`, `extractions.confirmed_at`, job confirmed with finished_at in one transaction; duplicate shipment or container 409 and nothing changes; shipment and container caps, the container cap counts the new rows; at most 20 containers). POST `/api/jobs/{id}/retry` (only failed, new queued job for the same document, enqueued after commit). GET `/api/shipments/{id}` has `document_id`. 21 tests in `tests/test_confirm.py`; backend 613 passed.
  - Frontend: `/documents` (upload, sample links, my documents with status in words, invite redeem when not invited), `/jobs/:id` (polls every 2 s while queued or processing; PDF iframe beside editable fields, hidden under 640 px with an "Open the PDF" link; warnings in a list and beside each field; add and remove containers; optional discharge date; failed shows the message, Try again and Enter by hand). Shipment page says "From a reviewed B/L" with a PDF link. 5 Vitest tests; 32 pass; lint and build green.
  - Checked live (uvicorn 8077, Celery worker, dev_redis, fake provider): register, invite 200, bl-2 upload 202, job reached needs_review with the planted warning; confirm with the planted number 422, corrected 201, again 409; shipment has document_id and 4 containers; dashboard lists them; job confirmed.
  - Browser check (Chrome, built app served by uvicorn with `STATIC_DIR=frontend/dist`, worker, dev_redis, fake provider): register, Documents page offers the invite field, code redeemed and the upload form appears; bl-2 uploaded, job page went to "Ready for your review" with the PDF beside the fields, the warning in the top list and beside container 2; corrected it, Confirm opened the shipment with "From a reviewed B/L" and a PDF link; dashboard listed the 4 containers. bl-1 also reached review. At 375 px (page in a 375 px frame; the window could not be resized) one column, PDF frame hidden, "Open the PDF" link, no sideways scroll.
  - Not done: the warning list shows the raw path ("containers.1.number"); the confirmed state links to the shipments list, not the shipment itself (the job has no shipment_id); encrypted or 4-page upload not tried in the browser (covered by 3.1 tests).

- UI restyle (asked by the user outside the plan, 2026-12-12). Review: pending.
  - "Cargo manifest" theme: paper background, navy ink, safety-orange accent, hazard stripe; Big Shoulders (headings), IBM Plex Sans (text), IBM Plex Mono (container numbers, dates, money). Fonts self-hosted through Fontsource npm packages (no external requests, free). Tokens and shared classes (`btn`, `btn-primary`, `card`, `input`, `alert-*`, `eyebrow`) in `frontend/src/index.css`; `components/Brand.tsx` wordmark.
  - Dashboard: count per status at the top (a `<dl>`, not list items), cards with a status stripe; status still in words. Login page: brand panel beside the form. Job and document status badges (`JOB_STYLE`). No text, label or behaviour changed.
  - Checked: lint, 32 Vitest tests, build green. Browser (built app on uvicorn 8077, local test account with a rule, 1 shipment, 5 containers): login, dashboard, shipment, rules, documents at 1489 px; at 375 px (in a frame) no sideways scroll on /, shipment, rules, documents.
  - Not checked in the browser after the restyle: the job review screen with a real extraction (needs Redis and the worker).

## Review of 2.7, 3.1, 3.2, 3.3 (2026-12-12, four read-only reviewers, own databases and ports)
All Common-block checks green in each (564 backend tests, alembic check, npm lint, 27 tests, build).
- 2.7 PASS. Headless Chrome: mid-session 401 lands on Log in (two 401s for /api/rules, no loop); 375 px no overflow; tier error names the tier and marks one input. Caps exact under 12 concurrent requests (1000 containers); demo total counted from the database; every 413 JSON with security headers.
- 3.1 FAIL. Finding 1 (Medium-High): `documents.py` `count_pages` has no total limit on decompression. A 715 KB PDF with 10 object streams of 70 MB each (each under pypdf's 75 MB per-stream cap) held the request 2.5+ min, about 145 s CPU, memory 117 to 759 MB (more than the 512 MB host), then was stored (202). One 70 MB stream alone took 21 s. Expected: 422 in bounded time and memory. No test. Everything else held (owner isolation, duplicate race, invite codes, limits, filenames, samples).
- 3.2 PASS. Crash drill, duplicate deliveries, two workers at once (fence discarded the loser), stale reclaim, Redis down at worker start, 30 concurrent uploads: all correct, one extraction per job. Minor: "invalid output retried once" only looks at the previous attempt, so invalid, timeout, invalid is retried again (still capped at 4 attempts); no test for that order. Upload with Redis down took 10.9 s (known).
- 3.3 PASS. Checked against the real SDK with a local capture server (nothing sent to Google): request body correct, one attempt per error, every error mapped as specified, key only in the header and in no log, repr or error. Minor: `scripts/eval.py` does not penalise invented extra containers (precision), which 3.3b's threshold reads; no test that `http_options()` is actually passed to `genai.Client`; eval exits 2 when refusing without a key (reviewer reads this as reasonable).

## Review of 1.7: PASS
Re-probed by the tech-lead against a running server (uvicorn with `--no-proxy-headers`, as in `start.sh`):
- Rotating `X-Forwarded-For`: register 5 then 429; login 20 then 429 with XFF, CF-Connecting-IP, X-Real-IP and Forwarded all rotated. With `CLIENT_IP_HEADER=CF-Connecting-IP`: rotating XFF still 5 then 429; requests without the header share one bucket.
- 40 concurrent logins from 40 different client addresses (all went through argon2): peak 223 MB, start 159 MB. 30 concurrent demo creations: peak 225 MB, all 201.
- 422 never echoes the password; lone surrogates in password, email or field name give 422.
- 70 KB body 413; chunked 1.6 MB 413; GET with a 200 KB body 413. The 413 for a body with a length is plain text (fix in 2.7).
- Paths of 301, 1206, 5005 and 20001 characters: 404 JSON. SPA fallback works for browser requests. Security headers on 200, 404, 413, 422.

## Review of M2: FAIL (fixed by task 2.7, review of 2.7 pending)
Checks re-run, all green: ruff check and format, 286 backend tests, alembic upgrade, check, downgrade base and upgrade, lint, 24 frontend tests, build.
Held up: owner isolation on every route (other user's id and a missing id both 404; my rules never apply to another user's containers); ids of 2^31, 2^63, 2^70, 0 and -1 are 404; input validation (rates, tiers, scope, dates, NUL, override, unknown fields); the engine matched 20 hand-worked cases (both `count_from`, free days 0, tier edges at 5 and 6 days, a 30-day overstay, gate-out on and after the last free day, month, year and 29 February) and the API matched 6 more at USLAX and an unknown port; the constant query count; demo: all six statuses, 10/hour per address, 100 in total, cleanup removes only demo users older than 7 days with their data, no password login.
Confirmed defects:
1. High: after a 401 in the middle of a session (session expired, demo account removed, logged out in another tab), every page shows "Loading…" forever with the old email in the header; even Log out does not leave. Only a reload helps. Reproduced twice in Chrome. The Vitest test passes but does not reproduce it (`frontend/src/api/queryClient.ts`: `client.clear()` runs before the user is set to null).
2. Medium: a gate-out date in the future is accepted; the container shows Closed with 59 chargeable days and USD 8626.50 on 2026-12-11 and drops to the bottom of the list (D49).
3. Medium: no per-account caps. A demo account (no sign-up) can add rows without limit; with 20,000 containers one dashboard call took 5.9 s and four parallel calls added 150 MB on this laptop (D51).
4. Medium: the demo daily total of 100 is in memory and resets on every restart (D52).
5. Low: container number typed as printed (`CSQU 305438 3`) fails with "String should have at most 11 characters" (D50).
6. Low: a tier error says "Input should be a valid decimal" without naming the tier, and no input is marked; a non-JSON error (plain-text 413, 500) shows "Cannot reach the server."

## Unverified
- CI has never run (nothing pushed). Docker image never built; `render.yaml` never applied; `start.sh` never run on Linux; Linux memory use; client address behind Render (1.6b).
- Gemini Flash-Lite daily request limit (only shown inside AI Studio).
- Format hook not active (optional).
- The child's 256 MB address-space limit (pp/pdfcheck.py) only applies on Linux and was never run there; check on Render that a normal upload still works.

## In progress
- Nothing. Next builder task: 3.5.

## Next
Reviews of 3.1b and 3.4. Then 3.5.
Ideas from 3.3: the Interactions error classes are imported from `google.genai._interactions` (underscore name, but the SDK's own compat layer documents it as the place for them); recheck on an SDK upgrade. Gemini's free tier may use uploaded content to improve Google's models (the 3.4 upload text says so).
Ideas from 3.2: an upload with Redis down waits for Celery's publish (10.8 s in the drill; a bare `enqueue` measured about 4 s whether publish retries are on, 1 or off, which matches the 4 s `broker_connection_timeout` and the slow refused connect on Windows; on Linux a refused connect fails at once). If it matters on Render, lower `broker_connection_timeout` or send after the response. A job whose id was lost while the worker keeps running is only re-sent at the next worker start (D55 as written). With `EXTRACTION_PROVIDER=gemini` before 3.3, every job fails as `internal`. Then 3.3b when a Gemini key exists, and 1.6b after the user deploys.
Ideas kept for M4: login holds a database connection while waiting for an argon2 slot (on a slow host 40 logins could time out the pool); dashboard wording ("-6" days left reads badly, "Date used" could say "Today at the port", cards that need a rule or a date could link to the fix); field messages are raw Pydantic text.

## Deploy steps (user only; type secrets only into the dashboards)
1. Fix the git identity first (see below). Create an empty public GitHub repository, add it as `origin`, push `main`, check CI is green.
2. Neon: project in Singapore; copy the direct (not pooled) connection string.
3. Render: New > Blueprint, pick the repository, paste the string as `DATABASE_URL`. Every item must show the Free plan; stop if anything asks for payment. After M3 also set `INVITE_CODES` and, once you have one, `GEMINI_API_KEY`.
4. `/api/health` is 200, register and log in work, logs show the worker `ready`. Note the memory graph. Then run task 1.6b.

## Waiting on the user (nothing here blocks 2.7 to 3.5)
- Git identity: every commit is authored `(old placeholder identity)`, with literal braces and `.con`. Fix `git config user.name` and `user.email` before the first push; the unpushed history can be re-authored then.
- GitHub repository, Neon and Render accounts (1.6). A Gemini API key from AI Studio (3.3b only); also read the daily limit shown there.
- Confirm assumptions A1 (time) and A2 (experience).
- Optional: Docker Desktop.

## Environment
- Python 3.12.10, uv 0.13, Node 26, gh logged in. No Docker, WSL or psql on PATH; portable PostgreSQL 17 in `.localpg/` (`scripts/pg.ps1`).
- Smart App Control is on: use `python -m <tool>` (D19, D24).
- The local `freeday` database was reset (downgrade base, upgrade) during the M2 review; it holds only test accounts, including 103 demo accounts from that review, so Try demo there answers 429 until they are 24 hours old (D52 working as designed). Browser checks for 2.7 used a separate throwaway database.

## Blockers
- None for 2.7 to 3.5.
