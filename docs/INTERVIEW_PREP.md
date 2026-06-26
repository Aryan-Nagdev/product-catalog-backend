# Interview Preparation Guide

Everything you need to confidently walk a Senior Backend Engineer through this project in a live interview.

---

## 1. Folder Structure

```
product-catalog-api/
├── app/
│   ├── api/v1/              # HTTP layer — thin, no business logic
│   │   ├── products.py      # Browse + get-by-id endpoints
│   │   └── router.py        # Versioned route aggregation
│   ├── core/
│   │   ├── config.py        # pydantic-settings env loading
│   │   ├── logging.py       # Structured stdout logging
│   │   └── pagination.py    # Cursor encode/decode
│   ├── db/
│   │   ├── base.py          # SQLAlchemy DeclarativeBase
│   │   ├── session.py       # Async engine + get_db dependency
│   │   └── url.py           # asyncpg SSL URL normalization
│   ├── models/product.py    # ORM model + index definitions
│   ├── repositories/        # Raw SQL/ORM queries only
│   ├── schemas/             # Pydantic request/response contracts
│   ├── services/            # Business rules (cursor logic, validation)
│   └── main.py              # FastAPI app factory
├── scripts/
│   ├── init_db.py           # CREATE TABLE
│   ├── seed_products.py     # Bulk 200k insert
│   ├── apply_indexes.py     # Index migration
│   ├── verify_query_plans.py # EXPLAIN ANALYZE proof
│   └── test_cursor_stability.py # Duplicate/miss demo
├── postman/                 # Importable API collection
├── docs/                    # Engineering notes, AI report, this file
├── render.yaml              # One-click Render deployment
├── .env.example
└── requirements.txt
```

**Why this structure?**

- **Testability** — Swap repository with mocks; test cursor logic in service layer.
- **Interview clarity** — "Routes handle HTTP, services handle rules, repositories handle SQL."
- **Versioned API** — `/api/v1/` allows future breaking changes without breaking clients.

---

## 2. Database Schema

```sql
CREATE TABLE products (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        VARCHAR(255) NOT NULL,
    category    VARCHAR(100) NOT NULL,
    price       NUMERIC(10, 2) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

**Design choices:**

- **UUID primary key** — Globally unique, safe for distributed inserts, no sequence hot-spotting.
- **NUMERIC(10,2) for price** — Exact decimal arithmetic (never FLOAT for money).
- **TIMESTAMPTZ** — Timezone-aware timestamps.
- **`created_at` is sort key** — Immutable after insert → stable pagination anchor.

---

## 3. API Flow

### Browse products

```
Client → GET /api/v1/products?page_size=20&category=Electronics&cursor=...
         ↓
FastAPI validates query params (page_size bounds, category length)
         ↓
ProductService.decode_cursor() — validates token, checks category match
         ↓
ProductRepository.list_products_keyset()
  SELECT * FROM products
  WHERE category = 'Electronics'                    -- if filtered
    AND (created_at, id) < (cursor_ts, cursor_id)  -- if not first page
  ORDER BY created_at DESC, id DESC
  LIMIT 21                                          -- page_size + 1
         ↓
ProductService builds response:
  - items = first 20 rows
  - has_next = (len(rows) > 20)
  - next_cursor = encode(last item's created_at, id, category)
         ↓
JSON response to client
```

### Get by ID

```
Client → GET /api/v1/products/{uuid}
         ↓
ProductRepository.get_by_id() — PK lookup
         ↓
404 if not found, else ProductRead JSON
```

---

## 4. Pagination Logic (Core Interview Topic)

### The problem

Assignment: ~50 products may be inserted/updated while user browses. Offset pagination breaks. Users must never see duplicates or miss products.

### The solution

**Keyset pagination** with sort order `(created_at DESC, id DESC)`:

```python
# First page — no WHERE on cursor
SELECT ... ORDER BY created_at DESC, id DESC LIMIT 21

# Next page — anchor to last seen row
SELECT ...
WHERE (created_at, id) < (:last_created_at, :last_id)
ORDER BY created_at DESC, id DESC
LIMIT 21
```

**Why `id` as tiebreaker?** Batch seed inserts share the same `created_at` timestamp. Without `id`, sort order is non-deterministic → duplicates possible.

**Why not sort by `updated_at`?** Updates would move rows between pages → cursor misses or duplicates.

**Cursor token:** Base64 JSON `{created_at, id, category}`. Category included so client can't switch filters mid-session.

**No total count:** Avoids O(n) COUNT(*) on 200k rows every request. Client uses `has_next` + `next_cursor`.

### Demo script

```bash
python -m scripts.test_cursor_stability
```

Shows offset produces duplicates after mid-browse inserts; cursor produces zero duplicates.

---

## 5. Seed Script

```bash
python -m scripts.seed_products
```

- **200,000 products** across 10 categories
- **5,000 rows per batch** via SQLAlchemy Core `insert()` — not ORM per-row
- **~21 seconds** on Neon (measured)
- Idempotent: skips if count already ≥ 200k

**Why batched insert?** Single 200k INSERT stresses memory and transaction log. Batches balance speed vs. reliability.

---

## 6. Performance Optimization

| Optimization | Where | Effect |
|---|---|---|
| Keyset vs offset | Repository | O(log n + k) vs O(offset + k) |
| Composite indexes | Model | Index-only scan, no sort |
| LIMIT + 1 | Repository | Single query for has_next |
| No COUNT(*) | API design | Removes full scan per request |
| asyncpg + async SQLAlchemy | Session | Non-blocking I/O under concurrency |
| pool_pre_ping | Engine | Reconnect stale Neon connections |

**Verify indexes:**

```bash
python -m scripts.verify_query_plans
```

Look for `Index Scan using ix_products_created_at_id_desc` — not `Seq Scan`.

---

## 7. Why This Is Production-Ready

1. **Correctness under mutation** — Keyset pagination proven with stability test.
2. **Layered architecture** — Separation of concerns, easy to extend.
3. **Configuration via environment** — 12-factor app; secrets not in code.
4. **Structured logging** — Request context logged at INFO.
5. **Input validation** — Pydantic + FastAPI Query constraints.
6. **Error handling** — 422 for bad cursor, 404 for missing product.
7. **Health endpoint** — `/health` for Render/load balancer checks.
8. **OpenAPI docs** — Auto-generated at `/docs`.
9. **Deployment config** — `render.yaml` for Render.
10. **Documentation** — README, engineering notes, Postman collection.

**What's intentionally deferred:** Auth, caching, Docker, migrations — documented as future improvements, not scope creep.

---

## 8. Senior Engineer Q&A

### "Why not use OFFSET? It's simpler."

OFFSET is simpler to implement but wrong for this requirement. When rows are inserted at the top of the sort order, OFFSET shifts the window — users see duplicates or miss rows. At page 5000, OFFSET 100000 also scans 100k rows. Keyset is O(log n + k) regardless of depth.

### "How do you guarantee no duplicates?"

The tuple filter `(created_at, id) < (cursor)` strictly excludes all rows at or above the cursor in sort order. Already-returned rows can't reappear.

### "How do you guarantee no missed products?"

Within a browse session, every row below the cursor remains reachable by continuing with `next_cursor`. New inserts above the cursor don't shift the window (unlike OFFSET). Updates to non-sort fields don't move rows.

### "What if two products have the same created_at?"

`id` tiebreaker makes the ordering total (deterministic). Index includes both columns.

### "Why no total count / page numbers?"

COUNT(*) on 200k rows is O(n) per request. Cursor APIs typically use `has_next` instead. If product needs totals, cache materialized counts or approximate counts (Redis / periodic job).

### "Why PostgreSQL over MongoDB?"

Relational model fits flat product rows. Composite B-tree indexes map directly to keyset queries. MVCC handles concurrent reads during inserts.

### "What happens if someone tampers with the cursor?"

Invalid base64/JSON → 422. Category mismatch → 422. Future: HMAC-sign cursors for untrusted clients.

### "How would you add authentication?"

API key middleware or JWT dependency in FastAPI before route handlers. Rate limit by key at reverse proxy (Render) or Redis sliding window.

### "How would you scale beyond 200k?"

Read replicas for browse queries, Redis cache for hot first pages, PgBouncer for connection pooling, partition by category if skewed.

### "Why sort by created_at not updated_at?"

`updated_at` changes on every edit → row moves in list → cursor pagination breaks. `created_at` is immutable → stable anchor.

### "Show me the index is actually used."

Run `python -m scripts.verify_query_plans`. Plans show `Index Scan using ix_products_created_at_id_desc`.

### "How did you test pagination correctness?"

`scripts/test_cursor_stability.py` inserts 50 rows mid-browse and compares duplicate counts: offset > 0, cursor = 0.

### "What's the time complexity of a browse request?"

O(log n + k) — B-tree index seek + read k rows. Independent of how deep the user has paginated.

---

## 9. Quick Demo Commands

```bash
# Setup
pip install -r requirements.txt
python -m scripts.init_db
python -m scripts.apply_indexes
python -m scripts.seed_products

# Run API
uvicorn app.main:app --reload --port 8000

# Prove pagination + indexes
python -m scripts.test_cursor_stability
python -m scripts.verify_query_plans

# First page
curl "http://localhost:8000/api/v1/products?page_size=5"

# Next page (paste next_cursor from response)
curl "http://localhost:8000/api/v1/products?page_size=5&cursor=PASTE_CURSOR"

# Category filter
curl "http://localhost:8000/api/v1/products?category=Electronics&page_size=5"
```

---

## 10. Deployment (Render + Neon)

1. Push repo to GitHub.
2. Create Neon project (or use existing) — copy `DATABASE_URL`, convert to `postgresql+asyncpg://...?sslmode=require`.
3. Render → New Web Service → connect repo → uses `render.yaml`.
4. Set `DATABASE_URL` env var in Render dashboard.
5. Run `init_db`, `apply_indexes`, `seed_products` locally against Neon (or add to build command once).
6. Health check: `https://your-app.onrender.com/health`.

See README for full deployment steps.
