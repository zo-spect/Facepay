"""Short-lived HMAC-signed session tokens for FacePay API authorization."""

import base64
import hmac
import hashlib
import json
import secrets
import time
from typing import Any, Dict, Optional

from app.config import MASTER_KEY, SESSION_TTL_SECONDS


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + padding).encode("ascii"))


def issue_session_token(
    subject_id: str,
    identity_masked: str,
    role: str = "CUSTOMER",
    ttl: int = SESSION_TTL_SECONDS,
) -> str:
    """Create a short-lived signed bearer/cookie token for a Customer or Merchant."""
    now = int(time.time())
    payload = {
        "sub": subject_id,
        "mob": identity_masked,
        "role": role,
        "iat": now,
        "exp": now + ttl,
        "jti": secrets.token_hex(8),
    }
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64encode(hmac.new(MASTER_KEY, body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_session_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    """Verify signature and expiration; return claims dict or None."""
    if not token or "." not in token:
        return None
    parts = token.split(".", 1)
    if len(parts) != 2:
        return None
    body, sig = parts
    expected_sig = _b64encode(hmac.new(MASTER_KEY, body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        payload = json.loads(_b64decode(body).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload
