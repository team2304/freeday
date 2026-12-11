# SPEC: FreeDay, a shipment document and demurrage tracker

"FreeDay" is a working name.

## Problem
Importers and small freight forwarders get containers discharged at a port and have a limited number of free days to collect them. After that the carrier or terminal charges demurrage per container per day. The facts needed to see this coming are spread over a Bill of Lading (B/L), an arrival notice or tracking page, and a carrier tariff or contract. They are usually joined by hand in a spreadsheet, and missed days cost money.

## Users
- Primary: an operations person at a small importer or forwarder who watches 5 to 200 containers.
- Secondary: a recruiter or engineer reviewing the project. They must understand it in 2 minutes without signing up.

## Core flow
1. Upload a B/L PDF.
2. A background job extracts shipment and container fields with an LLM.
3. The user reviews the extraction next to the PDF, corrects it, and confirms. Nothing from the LLM becomes live data without this step.
4. The user adds what the B/L does not carry: discharge date (and later gate-out date). Free-time rules supply free days and rates.
5. The dashboard lists containers by urgency, with last free day, days left, and cost so far.

## Where each fact really comes from
| Fact | On a B/L? | Real source | In this app |
|---|---|---|---|
| B/L number, carrier, vessel, voyage | Yes | B/L | Extracted, then reviewed |
| Port of loading and discharge | Yes | B/L | Extracted, then reviewed |
| Container numbers, size/type | Usually | B/L, packing list | Extracted, then reviewed |
| Incoterm | Sometimes, often absent | Commercial invoice, contract | Optional field |
| ETA | Usually no | Carrier booking or tracking, arrival notice | Typed by user, optional |
| Discharge date | No | Terminal or carrier tracking, arrival notice | Typed by user (arrival-notice extraction is a stretch) |
| Free days, daily rates | Rarely | Carrier tariff, service contract, quote | Free-time rules, with per-container override |
| Gate-out date | No | Terminal, trucker | Typed by user; stops the clock |

Every date and free-day value shows its source: `extracted`, `user`, `rule`. A missing value is shown as missing, never guessed.

## Demurrage rules (MVP)
All values are calendar dates, no times.

```
clock_start    = discharge_date            if rule.count_from = 'discharge_day'
               = discharge_date + 1 day    if rule.count_from = 'next_day'
last_free_day  = clock_start + free_days - 1
end_date       = gate_out_date, or today in the discharge port's timezone
chargeable     = max(0, end_date - last_free_day) in days
cost           = sum of the tier rate for each chargeable day 1..chargeable
days_left      = last_free_day - today
```

Status, first match wins: `needs_discharge_date`, `needs_rule`, `closed` (gate-out set), `overdue` (days_left < 0), `at_risk` (0 <= days_left <= 3), `safe`.

Rule choice, most specific first: container override of free days, then carrier + port + equipment type, then carrier + port, then carrier, then the user's default rule.

Status and cost are computed on read, never stored, so they cannot go stale while the free host sleeps.

## Data model
| Table | Key columns |
|---|---|
| `users` | id, email (unique), password_hash, is_demo, can_extract, created_at |
| `shipments` | id, owner_id, bl_number, carrier, vessel, voyage, pol_code, pod_code, eta, incoterm. Unique (owner_id, carrier, bl_number) |
| `containers` | id, shipment_id, number, iso_type, discharge_date, gate_out_date, free_days_override. Unique (shipment_id, number) |
| `free_time_rules` | id, owner_id, carrier?, port_code?, equipment_type?, free_days, count_from, currency |
| `rate_tiers` | id, rule_id, from_day, to_day?, daily_rate (NUMERIC) |
| `documents` | id, owner_id, shipment_id?, filename, content (BYTEA), sha256, size, pages, created_at. Unique (owner_id, sha256) |
| `extraction_jobs` | id, document_id, status, attempts, error_code, claimed_at, created_at, finished_at |
| `extractions` | id, job_id (unique), model, prompt_version, raw (JSONB), warnings (JSONB), confirmed_at |
| `ports` (seed) | code (UN/LOCODE), name, timezone |

Job status: `queued -> processing -> needs_review -> confirmed`, or `failed`. An automatic retry puts the job back to `queued`; a manual retry creates a new job for the same document (D56).

## API (all under `/api`)
| Method and path | Purpose |
|---|---|
| GET `/health` | Liveness. Does not touch the database |
| POST `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/demo`; GET `/auth/me` | Auth |
| POST `/auth/invite` | Redeem an invite code: grants `can_extract` (D54) |
| GET `/ports` | Seeded ports with time zones |
| GET, POST `/shipments`; GET, PATCH, DELETE `/shipments/{id}` | Shipments |
| POST `/shipments/{id}/containers`; PATCH, DELETE `/containers/{id}` | Containers |
| GET `/containers?status=&sort=` | Dashboard list with computed demurrage |
| GET, POST `/rules`; PATCH, DELETE `/rules/{id}` | Free-time rules |
| POST `/documents` (multipart) | Upload; returns 202 with job id |
| GET `/documents`; DELETE `/documents/{id}` | My uploads with their latest job; delete one (its jobs and results go with it) |
| GET `/samples/{name}` | Download one of the synthetic sample B/Ls (fixed list) |
| GET `/jobs/{id}` | Poll status |
| GET `/documents/{id}/file` | PDF for the review screen |
| POST `/jobs/{id}/confirm` | Reviewed fields become a shipment and containers, one transaction |
| POST `/jobs/{id}/retry` | Retry a failed job |

Every query is filtered by owner. Another user's object returns 404.

## Architecture
```
Browser (React)
   |
One Render web service (one Docker image)
   |- FastAPI: /api and the built React files
   |- Celery worker (--pool=solo)  <-- Render Key Value (Redis protocol)
   |
Neon PostgreSQL (data, uploaded PDFs, job state)      Gemini API (worker only)
```
PostgreSQL is the source of truth. The queue only carries job ids and may lose them.

## Failure handling
| Failure | Behaviour |
|---|---|
| LLM 429 or 5xx, timeout | Retry with exponential backoff, max 4 attempts, then `failed` with a retry button |
| Daily LLM quota used up | `failed` with a clear message; manual entry still works |
| LLM returns invalid JSON or fails the schema | One retry, then `failed` |
| Wrong or invented values | Deterministic checks (ISO 6346 container check digit, UN/LOCODE format, date sanity) produce warnings; user must confirm |
| Same task delivered twice | Worker claims the job with a conditional UPDATE; `extractions.job_id` is unique |
| Queue wiped or process restarted | At startup, re-enqueue jobs left `queued` or stale `processing` |
| Same file uploaded twice | sha256 match returns the existing document |
| Bad upload | Check magic bytes (not the extension), max 2 MB, max 3 pages, reject encrypted PDFs |
| Prompt injection inside a PDF | The LLM has no tools, output is schema-validated, a human confirms, text is rendered escaped |
| Cold start (about 1 minute) | State it on the login page and in the README |

## Security
- Argon2 password hashes. JWT in an httpOnly, Secure, SameSite=Lax cookie. State-changing requests require a custom header (CSRF).
- Secrets only in environment variables; `.env` is ignored; `.env.example` has names only.
- Rate limits on login, demo creation and upload.
- Live LLM extraction only for accounts with `can_extract` (granted by invite code), with per-user and global daily caps.
- Demo accounts get seeded data and a stored extraction result for the sample PDFs, labelled as such. No live LLM call.
- The upload screen says: use sample or redacted documents; the free LLM tier may use content to improve the provider's models.

## Non-goals
Detention, per diem and storage charges. Working-day or holiday calendars. Live carrier tracking APIs. Email or SMS alerts. Teams and roles. Payments. Mobile app. Photos or non-PDF uploads. Neo4j. RabbitMQ. Real tariff data (sample rules are fictional and labelled).

## Stretch, only after M5
1. Arrival-notice extraction to fill discharge date or ETA.
2. CSV export.
3. In-app "at risk" digest.

## What shows each job requirement
| Requirement | Evidence |
|---|---|
| FastAPI REST, React, PostgreSQL | The whole app |
| Celery with Redis | Extraction pipeline with retries and idempotency |
| LLM integration | Schema-validated extraction, validators, human review, accuracy test on samples |
| Testing, review, debugging | Test-first engine, CI, review agent, bug notes in DECISIONS |
| Structured thinking, failure | Source table and failure table above |
| Domain learning | Demurrage engine and domain glossary |
| Communication, used by others | Plain-language architecture page, demo video, user feedback log |

## Glossary
- **B/L**: the carrier's receipt and contract for the cargo.
- **Demurrage**: charge for a container staying in the terminal past free time.
- **Detention**: charge for keeping the carrier's container outside the terminal past free time.
- **Free time**: days before charges start.
- **Discharge**: unloading from the vessel. **Gate-out**: container leaves the terminal.
- **Incoterms**: standard trade terms saying who pays and bears risk at each leg.
