"""Telegram Mini App initData validation.

Validates the `initData` string that Telegram ships from the WebApp SDK to the
frontend, confirming the data was emitted by YOUR bot. Per Telegram spec:

  1. URL-decode the string into key=value pairs.
  2. Pop `hash`. Sort remaining pairs alphabetically, build `data_check_string`.
  3. `secret = HMAC_SHA256(key=b"WebAppData", message=bot_token)`.
  4. `computed = HMAC_SHA256(key=secret, data=data_check_string).hex()`.
  5. Compare with `received hash` via constant-time compare.
  6. Check `auth_date` not too old.
  7. Decode the `user` JSON subfield and return TelegramUser.

If any step fails the helper raises ValueError, which the FastAPI dependency
turns into HTTP 401.
"""
from __future__ import annotations

import hmac
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import parse_qsl

logger = logging.getLogger(__name__)


@dataclass
class TelegramUser:
    id: int
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    username: Optional[str] = None
    language_code: Optional[str] = None
    is_premium: bool = False

    @classmethod
    def from_dict(cls, d: dict) -> "TelegramUser":
        return cls(
            id=int(d["id"]),
            first_name=d.get("first_name"),
            last_name=d.get("last_name"),
            username=d.get("username"),
            language_code=d.get("language_code"),
            is_premium=str(d.get("is_premium", "")).lower() == "true",
        )


def _check_string(init_data: str) -> str:
    """Drop the hash, return key=value\n... sorted alphabetically."""
    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    parsed.pop("hash", None)
    return "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))


def _compute_hash(check_string: str, bot_token: str) -> str:
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    return hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()


def validate_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 86400,
) -> TelegramUser:
    """Validate initData and return the authenticated Telegram user."""
    if not init_data:
        raise ValueError("init data is empty")
    if not bot_token:
        # Server misconfiguration — refuse rather than auto-pick something.
        raise ValueError("server bot token not set (cannot verify signature)")

    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise ValueError("init data missing hash field")

    check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    computed = _compute_hash(check_string, bot_token)
    if not hmac.compare_digest(computed, received_hash):
        raise ValueError("init data signature mismatch")

    try:
        auth_date = int(parsed.get("auth_date", "0") or "0")
    except ValueError:
        raise ValueError("invalid auth_date")
    if auth_date <= 0:
        raise ValueError("missing auth_date")
    if time.time() - auth_date > max_age_seconds:
        raise ValueError("init data expired")

    raw_user = parsed.get("user")
    if not raw_user:
        raise ValueError("init data missing user field")
    try:
        user_dict = json.loads(raw_user)
    except (json.JSONDecodeError, TypeError):
        raise ValueError("init data user field not valid JSON")
    if "id" not in user_dict:
        raise ValueError("init data user missing id")

    return TelegramUser.from_dict(user_dict)


def sign_init_data(
    user: TelegramUser,
    bot_token: str,
    auth_date: Optional[int] = None,
) -> str:
    """
    Helper for tests: build a string that `_compute_hash` will reproduce.
    Mirrors what the Telegram SDK returns to the frontend.
    """
    auth_date = auth_date or int(time.time())
    raw = {
        "user": json.dumps(
            {
                "id": user.id,
                "first_name": user.first_name,
                "username": user.username,
                "is_premium": str(user.is_premium).lower(),
            },
            ensure_ascii=False,
        ),
        "auth_date": str(auth_date),
    }
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(raw.items()))
    hash_ = _compute_hash(check_string, bot_token)
    raw["hash"] = hash_
    # Render back the way Telegram does it — percent-encoded in canonical order
    pairs = sorted(raw.items())
    return "&".join(f"{k}={v}" for k, v in pairs)
