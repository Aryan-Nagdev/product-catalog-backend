# Engineering Notes

Technical decisions for the Product Catalog API — written for senior engineer review and live interview discussion.

---

## 1. Database Choice: PostgreSQL (Neon)

**Why PostgreSQL**

| Requirement | How PostgreSQL delivers |
|---|---|
| 200k+ rows with fast filtered browse | B-tree indexes on composite keys; predictable query plans |
| Concurrent inserts during browse | MVCC — readers don't block writers |
| ACID correctness | Strong consistency for catalog data |
| Production hosting | Neon provides managed Postgres with SSL, branching, and connection pooling |

**Why not MongoDB / SQLite / MySQL**

- **MongoDB**: Document model adds complexity without benefit for flat product rows. Offset/cursor on nested docs is harder to explain and index precisely.
- **SQLite**: Fine for dev; not ideal for concurrent production traffic at scale.
- **MySQL**: Viable, but PostgreSQL's composite tuple comparison `(created_at, id) < (...)` maps cleanly to keyset pagination.

**Why Neon specifically**

- Serverless Postgres with SSL out of the box (assignment-provided connection).
- Free tier suitable for internship/demo deployment.
- Same SQL and indexes as self-hosted Postgres — no vendor lock-in on query logic.

---

## 2. Pagination Strategy: Keyset (Cursor) Pagination

### Why OFFSET pagination is a bad choice

```
Page 1: SELECT ... ORDER BY created_at DESC LIMIT 20 OFFSET 0   → rows A1–A20
[50 new products inserted at the top]
Page 2: SELECT ... ORDER BY created_at DESC LIMIT 20 OFFSET 20  → rows shift!
```

**Problems:**

1. **Duplicates** — Rows that appeared on page 1 can reappear on page 2 because the window shifted down.
2. **Missed rows** — Rows that were on page 2 before inserts may never appear in the user's session.
3. **Performance** — `OFFSET n` forces PostgreSQL to scan and discard `n` rows. Page 5000 at offset 100,000 is O(n) regardless of indexes.
4. **Expensive COUNT(*)** — Returning `total` and `total_pages` requires a full-table count on every request.

### Why keyset pagination solves the issue

Each page is anchored to the **last seen position** in a stable sort order:

```sql
WHERE (created_at, id) < (:cursor_created_at, :cursor_id)
ORDER BY created_at DESC, id DESC
LIMIT 21
```

- **No duplicates** — Every subsequent page strictly picks rows *after* the cursor in sort order. Already-seen rows are excluded by the tuple comparison.
- **No missed rows** — Rows that existed below the cursor remain reachable. New inserts above the cursor don't shift the window.
- **Stable under updates** — Sort key is `created_at` + `id` (immutable after insert). Updating `name` or `price` does not move a product in the list.

**Trade-off (intentional):** Products inserted *after* the user starts browsing (above their cursor) won't appear until they start a new session. This is correct infinite-scroll behavior and avoids duplicates.

### Why it scales better

| Operation | OFFSET | Keyset |
|---|---|---|
| First page | O(limit) index scan | O(limit) index scan |
| Deep page (row 100,000) | O(offset + limit) — scans 100k rows | O(limit) — index seek from cursor |
| COUNT(*) per request | Required for total pages | Not needed — use `has_next` via limit+1 |
| Under concurrent inserts | Incorrect results | Correct results |

**Time complexity:** O(log n + k) per page where k = page size, thanks to B-tree index seek.

---

## 3. Indexing Strategy

### Indexes (current)

```sql
-- Browse all products (no category filter)
CREATE INDEX ix_products_created_at_id_desc
ON products (created_at DESC, id DESC);

-- Browse with category filter
CREATE INDEX ix_products_category_created_at_id_desc
ON products (category, created_at DESC, id DESC);
```

### Why each index exists

| Index | Query pattern | Reason |
|---|---|---|
| `ix_products_created_at_id_desc` | `ORDER BY created_at DESC, id DESC` + keyset filter | Index order matches query order → no sort step |
| `ix_products_category_created_at_id_desc` | `WHERE category = ?` + same order/filter | Leading `category` column enables index-only filter + ordered scan |
| Primary key on `id` | `GET /products/{id}` | O(log n) point lookup |

### Legacy indexes removed

Previous `(category)`, `(created_at)`, and `(category, created_at)` indexes were replaced. The new composite indexes are strict supersets for our query patterns — keeping both would slow writes without benefit.

### Verification

```bash
python -m scripts.apply_indexes
python -m scripts.verify_query_plans
```

Expected plan nodes: `Index Scan` using the indexes above — not `Seq Scan`.

---

## 4. Performance Considerations

### Query optimizations applied

1. **No COUNT(*)** on browse endpoint — eliminates full-table scan per request.
2. **LIMIT + 1 pattern** — fetch one extra row to set `has_next` without a second query.
3. **Composite keyset filter** — `(created_at, id)` tuple comparison uses index directly.
4. **Connection pooling** — SQLAlchemy async engine with `pool_pre_ping=True` for Neon resilience.
5. **Bulk seed** — 5,000-row batched inserts (~21s for 200k rows).

### Cursor token design

- Base64url-encoded JSON: `{created_at, id, category}`.
- Category embedded in cursor to prevent filter tampering mid-session.
- Stateless — no server-side session store required.

### Sort key immutability

`created_at` and `id` never change after insert. This is critical: sorting by `updated_at` would cause rows to jump pages during updates, breaking cursor correctness.

---

## 5. Time Complexity Summary

| Operation | Complexity | Notes |
|---|---|---|
| Browse page (keyset) | O(log n + k) | B-tree seek + read k rows |
| Browse page (offset) | O(offset + k) | Must skip offset rows |
| COUNT(*) | O(n) | Full table or index-only scan |
| Get by ID | O(log n) | Primary key lookup |
| Bulk seed batch | O(b) per batch | b = batch size, amortized O(n) total |

---

## 6. Future Improvements

| Improvement | When to add | Benefit |
|---|---|---|
| **Redis cache** | Hot categories, repeated first-page requests | Sub-ms response for cached pages |
| **Read replicas** | Read-heavy production traffic | Offload browse queries from primary |
| **Alembic migrations** | Team growth, schema evolution | Versioned, reversible schema changes |
| **Authentication (JWT/API keys)** | Public deployment | Rate limiting, access control |
| **Docker + docker-compose** | Local dev parity | Reproducible environments |
| **OpenTelemetry / Datadog** | Production ops | Latency tracing, slow query alerts |
| **Cursor signing (HMAC)** | Untrusted clients | Prevent cursor tampering |
| **Materialized category counts** | If totals become required | Avoid COUNT(*) at request time |
| **Connection pooler (PgBouncer / Neon pooler)** | Serverless scale | Reduce connection overhead |

---

## 7. Architecture

```
HTTP Request
    ↓
FastAPI Router (validation, OpenAPI)
    ↓
ProductService (cursor encode/decode, has_next logic)
    ↓
ProductRepository (keyset SQL)
    ↓
PostgreSQL (indexed seek)
```

Separation ensures each layer has one job — easy to test and explain in an interview.
