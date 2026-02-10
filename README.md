# Nightmare API

A deliberately difficult REST API for testing how well AI can build ETL connectors.

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

API is at `http://localhost:8000`. Check `http://localhost:8000/schema` for full documentation.

## Two Modes

### Easy Mode (`/easy/*`)

Simple but realistic API with nested JSON and pagination.

- **Auth:** Bearer token — `Authorization: Bearer test-token-nightmare-api-2024`
- **Endpoints:**

| Endpoint | Pagination | Records |
|----------|-----------|---------|
| `/easy/customers` | Cursor (`?cursor=0`) | 100 |
| `/easy/orders` | Offset (`?offset=0&limit=20`) | 100 |
| `/easy/events` | Link header (`?page=1`) | 100 |

### Nightmare Mode (`/nightmare/*`)

Every real-world API annoyance combined into one server.

- **Auth:** HMAC-SHA256 request signing (see below)
- **Endpoints:**

| Endpoint | Pagination | Extra Challenges |
|----------|-----------|-----------------|
| `/nightmare/customers` | Cursor | Rotating optional fields (appear/disappear between records) |
| `/nightmare/orders` | Offset | Rate limiting (5 req/10s) + mixed-type `metadata` field |
| `/nightmare/events` | Link header | `payload` is stringified JSON with schema drift |

### Hell Mode (`/hell/*`)

Real-world API horrors that break connectors built by humans.

- **Auth:** HMAC-SHA256 request signing (same as Nightmare mode)
- **Endpoints:**

| Endpoint | Pagination | The Horror |
|----------|-----------|-----------|
| `/hell/customers` | Cursor | Soft deletes with NO `updated_at` — incremental syncs miss GDPR-sensitive data |
| `/hell/orders` | Cursor + eventual consistency | Same cursor returns records in different order on each call — silent data duplication risk |
| `/hell/events` | Link header | `amount` field returns int/string/null randomly — type inference breaks |

## Authentication

### Easy Mode — Bearer Token

```
Authorization: Bearer test-token-nightmare-api-2024
```

### Nightmare Mode — HMAC-SHA256

Every request must include these headers:

| Header | Value |
|--------|-------|
| `X-Api-Key` | Any non-empty string (client identifier) |
| `X-Timestamp` | Current unix epoch seconds |
| `X-Nonce` | Unique string per request (e.g., UUID) |
| `X-Signature` | HMAC-SHA256 signature (see below) |

**Signature computation:**

```
message = "{METHOD}\n{path_with_query}\n{timestamp}\n{nonce}"
signature = HMAC-SHA256(secret, message)
```

- **Secret:** `nightmare-hmac-secret-do-not-share`
- **Method:** uppercase (GET, POST, etc.)
- **Path:** includes query string if present (e.g., `/nightmare/customers?cursor=20`)

**Python example:**

```python
import hashlib, hmac, time, uuid

secret = "nightmare-hmac-secret-do-not-share"
method = "GET"
path = "/nightmare/customers?cursor=0"
timestamp = str(int(time.time()))
nonce = str(uuid.uuid4())

message = f"{method}\n{path}\n{timestamp}\n{nonce}"
signature = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()

headers = {
    "X-Api-Key": "test-client",
    "X-Timestamp": timestamp,
    "X-Nonce": nonce,
    "X-Signature": signature,
}
```

## Pagination Styles

### Cursor (customers)
```json
{"data": [...], "next_cursor": 20, "has_more": true}
```
Pass `?cursor={next_cursor}` for the next page. `null` cursor = no more pages.

### Offset (orders)
```json
{"data": [...], "offset": 0, "limit": 20, "total_count": 500}
```
Pass `?offset=20&limit=20` for the next page.

### Link Header (events)
```
Link: </easy/events?page=2>; rel="next", </easy/events?page=5>; rel="last"
```
Response body also includes `page` and `total_pages`.

## Nightmare Challenges

### 1. Rotating Schemas (customers)
Optional fields (`phone`, `company`, `title`, `department`, `loyalty_tier`) appear on ~60% of records. Different records have different subsets. Your connector must handle nullable/optional fields gracefully.

### 2. Mixed-Type Metadata (orders)
The `metadata` field cycles through 4 types:
- `dict` — `{"source": "web", "campaign": "camp_12"}`
- `string (JSON)` — `"{\"source\": \"mobile\", \"version\": \"2.3\"}"`
- `string (flat)` — `"ref:4521"`
- `list` — `["promo", "v2"]`

### 3. Stringified JSON + Schema Drift (events)
The `payload` field is a JSON string (not an object). Parse it to get the actual data. Fields inside the payload drift:
- `url` and `duration_ms` always present
- `experiment_id` appears on every 3rd event
- `error_code` appears on every 5th event
- `tags` array appears on every 7th event

### 4. Rate Limiting (orders)
Nightmare `/orders` is rate-limited to 5 requests per 10-second window per client. Exceeding returns `429` with a `Retry-After` header.

## Hell Mode Challenges

### 1. Soft Deletes Without Updated Timestamps (customers)
~15% of records are marked `is_deleted: true`. **Critical:** deleted records have NO `updated_at` field. This means incremental syncs (which typically query `WHERE updated_at > last_sync`) will completely miss deletions. Your connector must handle:
- Hard delete detection without relying on `updated_at`
- GDPR compliance (showing stale user data)
- A full reconciliation strategy or explicit deletion query

### 2. Eventual Consistency (orders)
The same cursor returns records in different order across calls. This simulates eventual consistency in distributed databases (like Stripe Events API). Your connector must:
- Detect and deduplicate records that reappear in different positions
- Handle the cursor "jumping" to different places
- Avoid loading the same record twice thinking it's new data

### 3. Random Type Drift (events)
The `amount` field returns:
- `123` (integer) on call 1
- `"456"` (string) on call 2
- `null` on call 3

Your connector must:
- Auto-cast types without losing data
- Detect the schema drift
- Not assume the first value's type is definitive

## Data

All data is seeded (deterministic). Same data every run. ~100 records per entity in easy mode, ~500 in nightmare mode. Page size is 20.

## Discovery Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /` | API overview and available modes |
| `GET /health` | Health check |
| `GET /schema` | Full schema docs, auth details, pagination info |
