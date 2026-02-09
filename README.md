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

## Data

All data is seeded (deterministic). Same data every run. ~100 records per entity in easy mode, ~500 in nightmare mode. Page size is 20.

## Discovery Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /` | API overview and available modes |
| `GET /health` | Health check |
| `GET /schema` | Full schema docs, auth details, pagination info |
