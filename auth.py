"""Authentication helpers: Bearer token (easy) + HMAC (nightmare)."""

import hashlib
import hmac
import time
from fastapi import HTTPException, Request

# --- Easy mode: static bearer token ---
BEARER_TOKEN = "test-token-nightmare-api-2024"

# --- Nightmare mode: HMAC shared secret ---
HMAC_SECRET = "nightmare-hmac-secret-do-not-share"
HMAC_TOLERANCE_SECONDS = 300  # 5-minute window


def verify_bearer(request: Request) -> None:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = auth[len("Bearer "):]
    if token != BEARER_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid Bearer token")


def verify_hmac(request: Request) -> None:
    """Verify HMAC-SHA256 signature.

    Required headers:
        X-Api-Key:    client identifier (any non-empty string)
        X-Timestamp:  unix epoch seconds (string)
        X-Nonce:      unique per-request string
        X-Signature:  HMAC-SHA256(secret, METHOD + path + timestamp + nonce)
    """
    api_key = request.headers.get("X-Api-Key", "")
    timestamp = request.headers.get("X-Timestamp", "")
    nonce = request.headers.get("X-Nonce", "")
    signature = request.headers.get("X-Signature", "")

    if not all([api_key, timestamp, nonce, signature]):
        raise HTTPException(
            status_code=401,
            detail="HMAC auth requires headers: X-Api-Key, X-Timestamp, X-Nonce, X-Signature",
        )

    # Check timestamp freshness
    try:
        ts = int(timestamp)
    except ValueError:
        raise HTTPException(status_code=401, detail="X-Timestamp must be a unix epoch integer")

    now = int(time.time())
    if abs(now - ts) > HMAC_TOLERANCE_SECONDS:
        raise HTTPException(status_code=401, detail=f"Timestamp expired (tolerance={HMAC_TOLERANCE_SECONDS}s)")

    # Compute expected signature
    method = request.method.upper()
    path = request.url.path
    if request.url.query:
        path += f"?{request.url.query}"

    message = f"{method}\n{path}\n{timestamp}\n{nonce}"
    expected = hmac.new(
        HMAC_SECRET.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail="Invalid HMAC signature")
