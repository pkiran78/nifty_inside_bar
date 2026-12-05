"""Authentication helpers: Bearer token (Username+Password login) + X-Write-Key cron guard."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Optional

from fastapi import Header, HTTPException, status

from backend.app.config import settings

_EPHEMERAL_FALLBACK_KEY = secrets.token_hex(32)


def _signing_secret() -> bytes:
    """Returns a stable HMAC signing key for Bearer tokens."""
    seed = (
        settings.auth_secret_key.strip()
        or settings.app_write_key.strip()
        or settings.auth_password.strip()
        or _EPHEMERAL_FALLBACK_KEY
    )
    return seed.encode("utf-8")


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(val: str) -> bytes:
    pad = "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode(val + pad)


def is_auth_configured() -> bool:
    """Write authentication is always active (fail-closed)."""
    return True


def has_credentials_configured() -> bool:
    """Returns True when either AUTH_PASSWORD or APP_WRITE_KEY is non-empty."""
    return bool(settings.auth_password.strip() or settings.app_write_key.strip())


def verify_user_credentials(username: str, password: str) -> bool:
    """Verifies owner login credentials in constant time; returns False if unset."""
    expected_user = settings.auth_username.strip() or "kiran"
    expected_pass = settings.auth_password.strip() or settings.app_write_key.strip()
    if not expected_pass:
        return False
    user_ok = secrets.compare_digest(username.strip(), expected_user)
    pass_ok = secrets.compare_digest(password, expected_pass)
    return user_ok and pass_ok


def create_access_token(username: str) -> tuple[str, int]:
    """Creates an HMAC-SHA256 signed expiring Bearer token and returns (token, exp_ts)."""
    now = int(time.time())
    exp = now + max(1, int(settings.auth_token_ttl_hours)) * 3600
    payload = {"sub": username, "iat": now, "exp": exp}
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_signing_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}", exp


def verify_access_token(token: str) -> Optional[str]:
    """Validates Bearer token signature and expiration; returns username or None."""
    try:
        parts = token.strip().split(".")
        if len(parts) != 2:
            return None
        payload_b64, sig_b64 = parts
        expected_sig = hmac.new(_signing_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        data = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(data.get("exp", 0)) <= int(time.time()):
            return None
        sub = str(data.get("sub", "")).strip()
        return sub or None
    except Exception:
        return None


def extract_bearer_user(authorization: Optional[str]) -> Optional[str]:
    """Extracts and validates username from `Authorization: Bearer <token>`."""
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return verify_access_token(parts[1])


def require_write_key(
    authorization: Optional[str] = Header(default=None),
    x_write_key: Optional[str] = Header(default=None),
) -> Optional[str]:
    """
    Protects mutating endpoints (fail-closed). Accepts:
      1. Valid `Authorization: Bearer <token>` (from Username+Password UI login)
      2. Valid `X-Write-Key` header (for automated GitHub Actions / scripts)
    """
    user = extract_bearer_user(authorization)
    if user is not None:
        return user

    write_key = settings.app_write_key.strip()
    if write_key and x_write_key and secrets.compare_digest(x_write_key.strip(), write_key):
        return "automation"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Please sign in to modify trades or settings.",
    )
