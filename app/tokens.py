import base64
import hashlib
import hmac
import json

from app.config import get_settings


def sign_case_token(case_id: str) -> str:
    payload = base64.urlsafe_b64encode(case_id.encode()).decode().rstrip("=")
    sig = hmac.new(
        get_settings().pii_salt.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}.{sig}"


def verify_case_token(token: str) -> str | None:
    parts = token.split(".", 1)
    if len(parts) != 2:
        return None
    payload, sig = parts
    expected = hmac.new(
        get_settings().pii_salt.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    padded = payload + "=" * (-len(payload) % 4)
    return base64.urlsafe_b64decode(padded.encode()).decode()
