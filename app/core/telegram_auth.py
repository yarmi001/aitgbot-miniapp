"""Telegram Mini App initData validation.

Telegram WebApp SDK exposes `Telegram.WebApp.initData` as a string of
URL-encoded `key=value` pairs joined by `&`. The signing side (Telegram
servers) builds the data_check_string from the ENCODED bytes:

  1. Split init_data on `&` then on `=` (only the first `=`) so values stay
     URL-encoded. The order on the wire is canonical: keys sorted asc.
  2. Pop `hash`. Sort remaining pairs by key, build data_check_string as
     `\\n` separated `key=value`.
  3. `secret = HMAC_SHA256(key=b"WebAppData", message=bot_token)`.
  4. `computed = HMAC_SHA256(key=secret, data=data_check_string).hex()`.
  5. Constant-time compare to received `hash`.
  6. Check `auth_date` not too old.
  7. AFTER signature is verified, decode the `user` JSON subfield and return
     a TelegramUser.

Why keeping encoded bytes matters: `parse_qsl` URL-decodes values, so a
`user=%7B%22id%22%3A42%7D` becomes `{"id":42}`. The corresponding HMAC must
be computed over the ENCODED form; otherwise the secret will not match the
one Telegram servers produced.
"""
from __future__ import annotations

import hmac
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from typing import List, Tuple, Optional
from urllib.parse import unquote, quote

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


def _split_wire(init_data: str) -> List[Tuple[str, str]]:
    """Manual split that preserves URL-encoded bytes for the HMAC check.

    The wire format is `key=value&key=value&...`. Splitting on `&` then `=`
    (only the first `=` so values containing `=` are kept intact) yields the
    raw bytes that Telegram signed. Plus a guard for a stray trailing pair
    with no `=` (e.g., `?foo&bar=b`) — `bar=b` is fine, `foo` becomes
    `("foo", "")`.
    """
    out: List[Tuple[str, str]] = []
    for chunk in init_data.split("&"):
        if not chunk:
            continue
        if "=" in chunk:
            k, v = chunk.split("=", 1)
        else:
            k, v = chunk, ""
        out.append((k, v))
    return out


def _check_string(pairs) -> str:
    """Build data_check_string: drop `hash`, sort by key, join with '\\n'."""
    if isinstance(pairs, str):
        pairs = _split_wire(pairs)
    pairs = [(k, v) for k, v in pairs if k != "hash"]
    pairs.sort(key=lambda kv: kv[0])
    return "\n".join(f"{k}={v}" for k, v in pairs)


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
        raise ValueError("server bot token not set (cannot verify signature)")

    pairs = _split_wire(init_data)
    if not pairs:
        raise ValueError("init data had no parseable fields")

    pairs_by_key = dict(pairs)
    received_hash = pairs_by_key.pop("hash", None)
    if not received_hash:
        raise ValueError("init data missing hash field")

    # CRITICAL: build check_string from the ENCODED bytes (`pairs` values),
    # NOT from `unquote(pairs_by_key[…])`. Telegram signed the encoded form.
    check_string = _check_string(pairs)
    computed = _compute_hash(check_string, bot_token)
    if not hmac.compare_digest(computed, received_hash):
        logger.warning(
            "init_data HMAC mismatch: client_hash=%s computed=%s fields=%s",
            received_hash[:16], computed[:16], sorted(pairs_by_key.keys()),
        )
        raise ValueError("init data signature mismatch")

    raw_auth_date = pairs_by_key.get("auth_date", "0") or "0"
    try:
        auth_date = int(raw_auth_date)
    except ValueError:
        raise ValueError("invalid auth_date")
    if auth_date <= 0:
        raise ValueError("missing auth_date")
    if time.time() - auth_date > max_age_seconds:
        raise ValueError("init data expired")

    # Now that HMAC passed, decode just enough to read user JSON.
    raw_user_enc = pairs_by_key.get("user", "")
    if not raw_user_enc:
        raise ValueError("init data missing user field")
    try:
        user_dict = json.loads(unquote(raw_user_enc))
    except (json.JSONDecodeError, TypeError):
        raise ValueError("init data user field not valid JSON")
    if "id" not in user_dict:
        raise ValueError("init data user missing id")

    return TelegramUser.from_dict(user_dict)


def sign_init_data(
    user: TelegramUser,
    bot_token: str,
    auth_date: Optional[int] = None,
    extra: Optional[dict[str, str]] = None,
) -> str:
    """
    Build a string that `_compute_hash` will reproduce, mimicking what the
    Telegram Web App SDK sends to the frontend: URL-encoded values, keys
    alphabetically sorted, joined by '&', with `hash` appended at the end.

    `extra` lets you inject extra fields (e.g. query_id) so tests can exercise
    pairs Telegram occasionally adds.
    """
    auth_date = auth_date or int(time.time())
    raw: dict[str, str] = {
        "user": json.dumps(
            {
                "id": user.id,
                "first_name": user.first_name,
                "username": user.username,
                "is_premium": str(user.is_premium).lower(),
            },
            separators=(",", ":"),
            ensure_ascii=False,
        ),
        "auth_date": str(auth_date),
    }
    if extra:
        raw.update({k: str(v) for k, v in extra.items()})

    # Sign with values URL-encoded exactly as they appear on the wire.
    encoded = [(k, quote(v, safe="")) for k, v in raw.items()]
    encoded.sort(key=lambda kv: kv[0])
    check_string = "\n".join(f"{k}={v}" for k, v in encoded)
    hash_ = _compute_hash(check_string, bot_token)
    raw["hash"] = hash_

    encoded_full = [(k, quote(v, safe="")) for k, v in raw.items()]
    encoded_full.sort(key=lambda kv: kv[0])
    return "&".join(f"{k}={v}" for k, v in encoded_full)
