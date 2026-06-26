# AI Usage Report

Honest disclosure of AI tool usage during this assignment, as requested for transparency.

---

## Tools Used

| Tool | Purpose |
|---|---|
| **Cursor AI (Claude)** | Primary coding assistant — architecture, implementation, documentation, scripts |
| **Cursor Agent mode** | Multi-file edits, terminal commands, verification runs |

No other AI tools (ChatGPT, Copilot standalone, etc.) were used for this submission.

---

## What AI Generated

### Initial implementation (Part 1)

- Project scaffold: folder structure, `requirements.txt`, `.env.example`, `.gitignore`
- FastAPI app with layered architecture (routes → services → repositories)
- SQLAlchemy `Product` model with timestamps and initial indexes
- Bulk seed script (`scripts/seed_products.py`) with 5,000-row batches
- Basic offset-based pagination API
- Initial README
- Neon SSL URL handling (`app/db/url.py`) — asyncpg does not accept `sslmode` in connection strings

### Second implementation (Part 2 — this submission)

- **Keyset (cursor) pagination** — core assignment requirement
- Cursor encode/decode module (`app/core/pagination.py`)
- Refactored repository, service, schemas, and API endpoints
- Optimized composite indexes aligned to keyset query patterns
- Scripts: `apply_indexes.py`, `verify_query_plans.py`, `test_cursor_stability.py`
- Deployment: `render.yaml`, Postman collection
- Documentation: `ENGINEERING_NOTES.md`, `INTERVIEW_PREP.md`, updated README

---

## What Was Modified Manually / By Human Direction

- **Assignment requirements** — User specified FastAPI, PostgreSQL, Neon connection string, 200k seed target, and later explicitly required cursor pagination under concurrent changes.
- **"Do not over-engineer"** — Human constraint prevented adding Redis, Docker, Alembic, auth in v1.
- **"Start implementation directly"** — Skipped separate planning documents in favor of code-first delivery.
- **Review feedback loop** — User's second message reframed the real assignment goal (pagination correctness, not CRUD), which drove the offset → keyset refactor.

---

## Mistakes AI Made (and Fixes)

| Mistake | Impact | Fix |
|---|---|---|
| **Used OFFSET pagination initially** | Would fail assignment's core requirement under concurrent inserts | Replaced with keyset pagination |
| **`sslmode` in asyncpg URL** | `TypeError: connect() got an unexpected keyword argument 'sslmode'` | Created `prepare_asyncpg_url()` to strip sslmode and pass `ssl=True` |
| **Added `psycopg2-binary` for seed script** | Failed to build on Windows Python 3.14 (no wheel, missing pg_config) | Removed psycopg2; seed script uses async SQLAlchemy + asyncpg |
| **Overly clever import in service layer** | Used dynamic `__import__` for decode_cursor | Replaced with normal import |
| **README claimed offset pagination was fine** | Misleading for reviewers | Updated to document keyset as the chosen strategy |
| **Redundant indexes** | `(category)` + `(category, created_at)` duplicated work | Consolidated into `(category, created_at DESC, id DESC)` |

---

## What Was Learned

1. **Read the real requirement first** — The assignment's emphasis was pagination correctness under mutation, not CRUD completeness. AI defaulted to offset pagination because it's the common tutorial pattern.

2. **Driver-specific connection strings matter** — libpq `sslmode=require` works in `psql` but not in asyncpg. Always verify against the actual driver.

3. **Platform-specific dependencies** — `psycopg2-binary` is not always available as a prebuilt wheel. Sticking to one driver (asyncpg) reduced complexity.

4. **Indexes must match query shape exactly** — Keyset pagination needs `(sort_col, tiebreaker)` in the index, not just `(sort_col)`.

5. **Prove correctness with scripts** — `test_cursor_stability.py` demonstrates offset duplicates vs cursor zero duplicates under live inserts — stronger than claiming correctness in prose.

6. **AI output requires senior review** — Generated code runs and looks clean, but design decisions (pagination strategy, index shape, sort key immutability) need explicit human/architect validation.

---

## Verification Performed

- `python -m scripts.init_db` — tables created
- `python -m scripts.seed_products` — 200,000 rows in ~21 seconds
- `python -m scripts.apply_indexes` — keyset indexes applied
- `python -m scripts.verify_query_plans` — EXPLAIN ANALYZE confirms index usage
- `python -m scripts.test_cursor_stability` — cursor pagination: 0 duplicates under concurrent inserts
- Live API tests via HTTP — browse, category filter, cursor next page

---

## Statement

AI accelerated scaffolding and boilerplate. Architectural decisions (keyset pagination, index design, sort key choice, layered structure) were made to satisfy stated assignment requirements and industry best practices. All code was reviewed, tested against Neon, and refactored where AI's first attempt was insufficient.
