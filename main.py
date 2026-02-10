"""Nightmare API — a deliberately difficult API for testing ETL connector builders.

Two modes:
  /easy/*       — nested JSON, simple pagination, bearer auth
  /nightmare/*  — HMAC auth, rotating schemas, mixed pagination, rate limits, partial JSON

Run: uvicorn main:app --reload
"""

import math
import time
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from auth import BEARER_TOKEN, HMAC_SECRET, verify_bearer, verify_hmac
from data import (
    generate_customers,
    generate_events,
    generate_orders,
    generate_hell_customers,
    generate_hell_orders,
    generate_hell_events,
)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
EASY_CUSTOMER_COUNT = 100
EASY_ORDER_COUNT = 100
EASY_EVENT_COUNT = 100
NIGHTMARE_CUSTOMER_COUNT = 500
NIGHTMARE_ORDER_COUNT = 500
NIGHTMARE_EVENT_COUNT = 500
PAGE_SIZE = 20

# Rate limiter config (nightmare mode only)
RATE_LIMIT_MAX = 5  # requests per window
RATE_LIMIT_WINDOW = 10  # seconds

# ---------------------------------------------------------------------------
# Pre-generate data (deterministic, seeded)
# ---------------------------------------------------------------------------
EASY_CUSTOMERS = generate_customers(EASY_CUSTOMER_COUNT, nightmare=False)
EASY_ORDERS = generate_orders(EASY_ORDER_COUNT, EASY_CUSTOMER_COUNT, nightmare=False)
EASY_EVENTS = generate_events(EASY_EVENT_COUNT, EASY_CUSTOMER_COUNT, nightmare=False)

NIGHTMARE_CUSTOMERS = generate_customers(NIGHTMARE_CUSTOMER_COUNT, nightmare=True)
NIGHTMARE_ORDERS = generate_orders(NIGHTMARE_ORDER_COUNT, NIGHTMARE_CUSTOMER_COUNT, nightmare=True)
NIGHTMARE_EVENTS = generate_events(NIGHTMARE_EVENT_COUNT, NIGHTMARE_CUSTOMER_COUNT, nightmare=True)

# Hell mode: real-world API horrors
HELL_CUSTOMERS = generate_hell_customers(NIGHTMARE_CUSTOMER_COUNT)
HELL_ORDERS = generate_hell_orders(NIGHTMARE_ORDER_COUNT, NIGHTMARE_CUSTOMER_COUNT)
HELL_EVENTS = generate_hell_events(NIGHTMARE_EVENT_COUNT, NIGHTMARE_CUSTOMER_COUNT)

# Eventual consistency: track query counter to return different data per cursor
_hell_orders_query_counter: dict[str, int] = {}

# ---------------------------------------------------------------------------
# Rate limiter state (in-memory, per-client)
# ---------------------------------------------------------------------------
_rate_buckets: dict[str, list[float]] = {}


def _check_rate_limit(client_id: str) -> int | None:
    """Return Retry-After seconds if rate-limited, else None."""
    now = time.time()
    bucket = _rate_buckets.setdefault(client_id, [])
    # Prune old entries
    bucket[:] = [t for t in bucket if now - t < RATE_LIMIT_WINDOW]
    if len(bucket) >= RATE_LIMIT_MAX:
        oldest = min(bucket)
        retry_after = math.ceil(RATE_LIMIT_WINDOW - (now - oldest))
        return max(retry_after, 1)
    bucket.append(now)
    return None


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Nightmare API",
    description="A deliberately difficult API for testing ETL connector builders.",
    version="1.0.0",
)


# ---------------------------------------------------------------------------
# Health / Discovery
# ---------------------------------------------------------------------------
@app.get("/")
def root():
    return {
        "name": "Nightmare API",
        "version": "1.0.0",
        "modes": {
            "easy": {
                "base_path": "/easy",
                "auth": "Bearer token",
                "endpoints": ["/easy/customers", "/easy/orders", "/easy/events"],
            },
            "nightmare": {
                "base_path": "/nightmare",
                "auth": "HMAC-SHA256",
                "endpoints": ["/nightmare/customers", "/nightmare/orders", "/nightmare/events"],
            },
        },
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/schema")
def schema():
    """Describe entities and their fields (discovery endpoint)."""
    return {
        "entities": {
            "customers": {
                "fields": ["id", "first_name", "last_name", "email", "address", "created_at"],
                "nightmare_extra": ["phone", "company", "title", "department", "loyalty_tier (rotating)"],
            },
            "orders": {
                "fields": ["id", "customer_id", "status", "line_items", "total", "currency", "created_at"],
                "nightmare_extra": ["metadata (mixed-type: dict | JSON string | flat string | list)"],
            },
            "events": {
                "fields": ["id", "event_type", "user_id", "payload", "timestamp"],
                "nightmare_extra": ["payload is stringified JSON with drifting schema"],
            },
        },
        "auth": {
            "easy": {
                "type": "bearer",
                "token": BEARER_TOKEN,
                "header": "Authorization: Bearer <token>",
            },
            "nightmare": {
                "type": "hmac-sha256",
                "secret": HMAC_SECRET,
                "headers": ["X-Api-Key", "X-Timestamp", "X-Nonce", "X-Signature"],
                "signature_format": "HMAC-SHA256(secret, METHOD\\npath_with_query\\ntimestamp\\nnonce)",
            },
        },
        "pagination": {
            "customers": "cursor (field: next_cursor)",
            "orders": "offset (params: offset, limit; field: total_count)",
            "events": "Link header (rel=next)",
        },
        "rate_limiting": {
            "nightmare_only": True,
            "orders_endpoint": f"{RATE_LIMIT_MAX} requests per {RATE_LIMIT_WINDOW}s window",
            "retry_after_header": True,
        },
    }


# ===========================================================================
# EASY MODE
# ===========================================================================

# --- Customers: cursor pagination ---
@app.get("/easy/customers")
def easy_customers(request: Request, cursor: int = Query(0, ge=0)):
    verify_bearer(request)
    start = cursor
    end = min(start + PAGE_SIZE, len(EASY_CUSTOMERS))
    page = EASY_CUSTOMERS[start:end]
    next_cursor = end if end < len(EASY_CUSTOMERS) else None
    return {
        "data": page,
        "next_cursor": next_cursor,
        "has_more": next_cursor is not None,
    }


# --- Orders: offset pagination ---
@app.get("/easy/orders")
def easy_orders(
    request: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(PAGE_SIZE, ge=1, le=100),
):
    verify_bearer(request)
    page = EASY_ORDERS[offset : offset + limit]
    return {
        "data": page,
        "offset": offset,
        "limit": limit,
        "total_count": len(EASY_ORDERS),
    }


# --- Events: Link-header pagination ---
@app.get("/easy/events")
def easy_events(request: Request, page: int = Query(1, ge=1)):
    verify_bearer(request)
    start = (page - 1) * PAGE_SIZE
    end = min(start + PAGE_SIZE, len(EASY_EVENTS))
    page_data = EASY_EVENTS[start:end]
    total_pages = math.ceil(len(EASY_EVENTS) / PAGE_SIZE)

    headers = {}
    links = []
    if page < total_pages:
        next_url = f"/easy/events?page={page + 1}"
        links.append(f'<{next_url}>; rel="next"')
    if page > 1:
        prev_url = f"/easy/events?page={page - 1}"
        links.append(f'<{prev_url}>; rel="prev"')
    links.append(f'</easy/events?page={total_pages}>; rel="last"')
    links.append(f'</easy/events?page=1>; rel="first"')
    headers["Link"] = ", ".join(links)

    return JSONResponse(
        content={"data": page_data, "page": page, "total_pages": total_pages},
        headers=headers,
    )


# ===========================================================================
# NIGHTMARE MODE
# ===========================================================================

# --- Customers: HMAC auth + cursor pagination + rotating fields ---
@app.get("/nightmare/customers")
def nightmare_customers(request: Request, cursor: int = Query(0, ge=0)):
    verify_hmac(request)
    start = cursor
    end = min(start + PAGE_SIZE, len(NIGHTMARE_CUSTOMERS))
    page = NIGHTMARE_CUSTOMERS[start:end]
    next_cursor = end if end < len(NIGHTMARE_CUSTOMERS) else None
    return {
        "data": page,
        "next_cursor": next_cursor,
        "has_more": next_cursor is not None,
    }


# --- Orders: HMAC auth + rate limiting + offset pagination + mixed metadata ---
@app.get("/nightmare/orders")
def nightmare_orders(
    request: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(PAGE_SIZE, ge=1, le=100),
):
    verify_hmac(request)

    # Rate limiting per client
    client_id = request.headers.get("X-Api-Key", "unknown")
    retry_after = _check_rate_limit(client_id)
    if retry_after is not None:
        return JSONResponse(
            status_code=429,
            content={"error": "Rate limit exceeded", "retry_after": retry_after},
            headers={"Retry-After": str(retry_after)},
        )

    page = NIGHTMARE_ORDERS[offset : offset + limit]
    return {
        "data": page,
        "offset": offset,
        "limit": limit,
        "total_count": len(NIGHTMARE_ORDERS),
    }


# --- Events: HMAC auth + Link-header pagination + stringified payload + schema drift ---
@app.get("/nightmare/events")
def nightmare_events(request: Request, page: int = Query(1, ge=1)):
    verify_hmac(request)
    start = (page - 1) * PAGE_SIZE
    end = min(start + PAGE_SIZE, len(NIGHTMARE_EVENTS))
    page_data = NIGHTMARE_EVENTS[start:end]
    total_pages = math.ceil(len(NIGHTMARE_EVENTS) / PAGE_SIZE)

    headers = {}
    links = []
    if page < total_pages:
        next_url = f"/nightmare/events?page={page + 1}"
        links.append(f'<{next_url}>; rel="next"')
    if page > 1:
        prev_url = f"/nightmare/events?page={page - 1}"
        links.append(f'<{prev_url}>; rel="prev"')
    links.append(f'</nightmare/events?page={total_pages}>; rel="last"')
    links.append(f'</nightmare/events?page=1>; rel="first"')
    headers["Link"] = ", ".join(links)

    return JSONResponse(
        content={"data": page_data, "page": page, "total_pages": total_pages},
        headers=headers,
    )


# ===========================================================================
# HELL MODE - Real-world API horrors that break connectors
# ===========================================================================

# --- Customers: soft deletes (no updated_at on deleted records) ---
@app.get("/hell/customers")
def hell_customers(request: Request, cursor: int = Query(0, ge=0)):
    verify_hmac(request)
    start = cursor
    end = min(start + PAGE_SIZE, len(HELL_CUSTOMERS))
    page = HELL_CUSTOMERS[start:end]
    next_cursor = end if end < len(HELL_CUSTOMERS) else None
    return {
        "data": page,
        "next_cursor": next_cursor,
        "has_more": next_cursor is not None,
    }


# --- Orders: eventual consistency (cursor returns different data each time) ---
@app.get("/hell/orders")
def hell_orders(
    request: Request,
    cursor: int = Query(0, ge=0),
):
    verify_hmac(request)

    # Eventual consistency: randomly reorder results based on query counter
    # Same cursor might return records in different order between calls
    client_id = request.headers.get("X-Api-Key", "unknown")
    call_num = _hell_orders_query_counter.get(client_id, 0)
    _hell_orders_query_counter[client_id] = call_num + 1

    # Shuffle data every 3 calls (simulates eventual consistency)
    data = list(HELL_ORDERS)
    if call_num % 3 == 0:
        # Re-sort by different criteria each time
        if call_num % 6 == 0:
            data.sort(key=lambda x: x["id"])  # by ID
        else:
            data.sort(key=lambda x: x["total"], reverse=True)  # by total desc

    # Now paginate the (possibly reordered) data
    start = cursor
    end = min(start + PAGE_SIZE, len(data))
    page = data[start:end]
    next_cursor = end if end < len(data) else None

    return {
        "data": page,
        "offset": cursor,
        "limit": PAGE_SIZE,
        "total_count": len(data),
        "next_cursor": next_cursor,
        "has_more": next_cursor is not None,
    }


# --- Events: random type drift (amount field is int, string, or null) ---
@app.get("/hell/events")
def hell_events(request: Request, page: int = Query(1, ge=1)):
    verify_hmac(request)
    start = (page - 1) * PAGE_SIZE
    end = min(start + PAGE_SIZE, len(HELL_EVENTS))
    page_data = HELL_EVENTS[start:end]
    total_pages = math.ceil(len(HELL_EVENTS) / PAGE_SIZE)

    headers = {}
    links = []
    if page < total_pages:
        next_url = f"/hell/events?page={page + 1}"
        links.append(f'<{next_url}>; rel="next"')
    if page > 1:
        prev_url = f"/hell/events?page={page - 1}"
        links.append(f'<{prev_url}>; rel="prev"')
    links.append(f'</hell/events?page={total_pages}>; rel="last"')
    links.append(f'</hell/events?page=1>; rel="first"')
    headers["Link"] = ", ".join(links)

    return JSONResponse(
        content={"data": page_data, "page": page, "total_pages": total_pages},
        headers=headers,
    )
