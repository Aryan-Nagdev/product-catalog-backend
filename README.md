# Product Catalog API

Production-ready FastAPI backend for browsing and filtering a **200k+ product catalog** with **cursor (keyset) pagination** — correct under concurrent inserts and updates.

Built for senior engineer review and live interview walkthroughs.

## Highlights

- **Keyset pagination** — no duplicates, no missed rows while ~50 products change during browse
- **O(log n + k) browse queries** — index-backed, no OFFSET, no COUNT(*)
- **PostgreSQL (Neon)** — composite indexes verified with EXPLAIN ANALYZE
- **OpenAPI docs** at `/docs` + Postman collection included
- **Render deployment** via `render.yaml`

## Tech Stack

| Layer | Choice | Why |
|-------|--------|-----|
| Framework | FastAPI | Async, OpenAPI, Pydantic validation |
| Database | PostgreSQL (Neon) | B-tree indexes, MVCC, 200k+ row performance |
| ORM | SQLAlchemy 2.0 async | Type-safe, repository pattern |
| Driver | asyncpg | Fast async PostgreSQL I/O |
| Hosting | Render (web) + Neon (DB) | Free tier, SSL, health checks |

## Project Structure

```
product-catalog-api/
├── app/
│   ├── api/v1/              # REST endpoints
│   ├── core/                # Config, logging, cursor pagination
│   ├── db/                  # Engine, session, URL helpers
│   ├── models/              # SQLAlchemy models + indexes
│   ├── repositories/        # Keyset SQL queries
│   ├── schemas/             # Pydantic response models
│   ├── services/            # Cursor logic, validation
│   └── main.py
├── scripts/
│   ├── init_db.py           # Create tables
│   ├── apply_indexes.py     # Keyset index migration
│   ├── seed_products.py     # Bulk 200k insert
│   ├── verify_query_plans.py # EXPLAIN ANALYZE proof
│   └── test_cursor_stability.py # Pagination correctness demo
├── postman/                 # Postman collection
├── docs/
│   ├── ENGINEERING_NOTES.md # Design decisions
│   ├── AI_USAGE_REPORT.md   # AI transparency report
│   └── INTERVIEW_PREP.md    # Live interview guide
├── render.yaml              # Render deployment
├── .env.example
└── requirements.txt
```

## Requirements

- Python 3.11+ (3.12 recommended for Render)
- PostgreSQL (Neon recommended)

## Installation

```bash
cd product-catalog-api
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env   # then set DATABASE_URL
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | `postgresql+asyncpg://...?sslmode=require` | **required** |
| `APP_NAME` | API title | Product Catalog API |
| `DEBUG` | SQL echo | false |
| `LOG_LEVEL` | Logging level | INFO |
| `DEFAULT_PAGE_SIZE` | Default page size | 20 |
| `MAX_PAGE_SIZE` | Max page size | 100 |

**Neon note:** Keep `sslmode=require` in the URL — the app converts it to `ssl=True` for asyncpg automatically.

## Database Setup

```bash
python -m scripts.init_db
python -m scripts.apply_indexes    # keyset pagination indexes
python -m scripts.seed_products    # ~200k products, batched bulk insert (~21s)
```

## Running Locally

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

| Resource | URL |
|----------|-----|
| API | http://localhost:8000 |
| Swagger UI (OpenAPI) | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |
| Health | http://localhost:8000/health |

## API Documentation

### Interactive (Swagger / OpenAPI)

FastAPI auto-generates OpenAPI 3 spec at `/docs` and `/openapi.json`. Every endpoint includes parameter descriptions and response schemas.

### Postman

Import `postman/Product_Catalog_API.postman_collection.json`.

Set `baseUrl` variable to your server (e.g. `http://localhost:8000` or Render URL).

---

## API Endpoints

### `GET /health`

Health check for load balancers (Render uses this).

### `GET /api/v1/products` — Browse (cursor pagination)

**First page:**

```
GET /api/v1/products?page_size=20
```

**Next page** — use `next_cursor` from previous response:

```
GET /api/v1/products?page_size=20&cursor=<next_cursor>
```

**Filter by category:**

```
GET /api/v1/products?category=Electronics&page_size=20
```

| Param | Type | Description |
|-------|------|-------------|
| `page_size` | int | Items per page (default 20, max 100) |
| `cursor` | string | Opaque cursor from `next_cursor`. Omit on first page. |
| `category` | string | Optional category filter |

**Response:**

```json
{
  "items": [
    {
      "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "name": "Premium Widget #42",
      "category": "Electronics",
      "price": "129.99",
      "created_at": "2025-06-26T10:00:00Z",
      "updated_at": "2025-06-26T10:00:00Z"
    }
  ],
  "page_size": 20,
  "next_cursor": "eyJjcmVhdGVkX2F0Ijoi...",
  "has_next": true
}
```

Stop paginating when `has_next` is `false`.

### `GET /api/v1/products/{product_id}`

Single product by UUID. Returns `404` if not found.

---

## Pagination Design

### Why not OFFSET?

| Problem | OFFSET | Keyset (cursor) |
|---------|--------|-----------------|
| Duplicates during inserts | Yes | No |
| Missed rows during inserts | Yes | No |
| Deep page performance | O(offset) scan | O(log n + k) index seek |
| COUNT(*) per request | Required for page numbers | Not needed |

### How keyset works

Sort: `created_at DESC, id DESC` (stable — `created_at` and `id` never change after insert).

```sql
WHERE (created_at, id) < (:cursor_created_at, :cursor_id)
ORDER BY created_at DESC, id DESC
LIMIT 21   -- page_size + 1 to detect has_next
```

See [docs/ENGINEERING_NOTES.md](docs/ENGINEERING_NOTES.md) for full analysis.

### Prove correctness

```bash
python -m scripts.test_cursor_stability
```

Inserts 50 products mid-browse — offset produces duplicates; cursor produces zero.

---

## Indexes

```sql
CREATE INDEX ix_products_created_at_id_desc
  ON products (created_at DESC, id DESC);

CREATE INDEX ix_products_category_created_at_id_desc
  ON products (category, created_at DESC, id DESC);
```

Verify index usage:

```bash
python -m scripts.verify_query_plans
```

---

## Deployment (Render + Neon)

### 1. Database (Neon)

1. Create project at [neon.tech](https://neon.tech)
2. Copy connection string
3. Convert to async format: `postgresql+asyncpg://user:pass@host/db?sslmode=require`

### 2. Run migrations + seed (once)

```bash
python -m scripts.init_db
python -m scripts.apply_indexes
python -m scripts.seed_products
```

### 3. Deploy API (Render)

1. Push this repo to GitHub
2. [Render Dashboard](https://dashboard.render.com) → New → Blueprint → connect repo
3. Set `DATABASE_URL` environment variable
4. Deploy — `render.yaml` configures build/start/health check

Or manually: New Web Service → Python → Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

### 4. Verify

```bash
curl https://your-app.onrender.com/health
curl "https://your-app.onrender.com/api/v1/products?page_size=5"
```

---

## Documentation

| Document | Purpose |
|----------|---------|
| [docs/ENGINEERING_NOTES.md](docs/ENGINEERING_NOTES.md) | DB choice, pagination, indexes, complexity, future improvements |
| [docs/AI_USAGE_REPORT.md](docs/AI_USAGE_REPORT.md) | AI tool usage transparency |
| [docs/INTERVIEW_PREP.md](docs/INTERVIEW_PREP.md) | Folder structure, API flow, Q&A for live interview |

## License

MIT
