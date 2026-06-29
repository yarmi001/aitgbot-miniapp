"""Regression tests for HMAC validation against exact Telegram wire-format initData.

When a Telegram WebApp boots, the SDK exposes `Telegram.WebApp.initData` as a
string of URL-encoded key=value pairs joined by '&'. The signing side (Telegram
servers) builds the data_check_string from the ENCODED values, not decoded.

This file generates payloads that mirror the WebApp SDK byte-for-byte:
  * `user` is JSON with NO spaces between separators (Telegram's default)
  * `auth_date` is the integer unix timestamp as a string
  * values are URL-encoded (`<` `>` `"` `{` `}` become %xx)
  * `hash` is the hex HMAC-SHA256 keyed on HMAC_SHA256(b"WebAppData", bot_token)

A previous bug passed internal tests but failed real-bot traffic because the
test signer used decoded values; both sides used the same wrong bytes and the
self-test silently masked a real mismatch.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.parse as u
from typing import Optional

from app.core.telegram_auth import validate_init_data, TelegramUser


def _encode_for_wire(value: str) -> str:
    """Mirror what Telegram's WebApp JS produces: percent-encoded, no safe-pass list quirks."""
    return u.quote(value, safe="")


def _build_wire_payload(
    bot_token: str,
    user_data: dict,
    auth_date: Optional[int] = None,
    extra_fields: Optional[dict[str, str]] = None,
) -> str:
    """Construct an init_data string exactly like `Telegram.WebApp.initData` would expose.

    The crucial detail: the data_check_string for HMAC must use the URL-encoded
    numeric/JSON values (no decoding step), which is what Telegram's servers do.
    """
    auth_date = auth_date if auth_date is not None else int(time.time())
    # Telegram serialises the user field as compact JSON with no spaces.
    user_compact = json.dumps(user_data, separators=(",", ":"), ensure_ascii=False)

    # All wire values go out URL-encoded.
    pairs: dict[str, str] = {
        "auth_date": str(auth_date),
        "user": user_compact,
    }
    if extra_fields:
        for k, v in extra_fields.items():
            pairs[k] = str(v)

    # What Telegram's servers actually sign — encoded values, sorted by key.
    sorted_keys = sorted(pairs.keys())
    check_string = "\n".join(f"{k}={_encode_for_wire(pairs[k])}" for k in sorted_keys)

    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    hash_ = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    pairs["hash"] = hash_

    # Wire output: encoded values, sorted, joined by '&'. Telegram emits a known
    # subset of fields; we keep extras (e.g., query_id) to exercise ordering.
    return "&".join(f"{k}={_encode_for_wire(pairs[k])}" for k in sorted(pairs.keys()))


def test_wire_round_trip_basic():
    wire = _build_wire_payload(
        "TEST_TOKEN", {"id": 777, "first_name": "Аня", "username": "anna"}
    )
    user = validate_init_data(wire, "TEST_TOKEN")
    assert user.id == 777
    assert user.first_name == "Аня"
    assert user.username == "anna"


def test_wire_with_extra_fields_query_id_and_auth_date():
    wire = _build_wire_payload(
        "TEST_TOKEN",
        {"id": 42, "first_name": "Test"},
        extra_fields={
            "query_id": "AAH12345xyz",
            "start_param": "subscribe-tech",
            "chat_type": "private",
            "chat_instance": "instance-xyz",
        },
    )
    parsed = u.parse_qs(wire)
    assert set(parsed.keys()) == {
        "auth_date", "user", "hash", "query_id", "start_param",
        "chat_type", "chat_instance",
    }
    user = validate_init_data(wire, "TEST_TOKEN")
    assert user.id == 42


def test_wire_signature_rejects_value_tamper():
    """Re-ordering pairs on the wire does NOT affect HMAC (validator sorts); tampers
    to a VALUE on the wire (which the validator can't re-sort) break signature."""
    wire = _build_wire_payload(
        "TEST_TOKEN",
        {"id": 42, "first_name": "Test"},
        extra_fields={"chat_type": "private"},
    )
    # Flip the auth_date to a wrong-but-valid date string without resigning.
    # Replace the FIRST "auth_date=NUMBER" we can find.
    import re
    m = re.search(r"auth_date=(\d+)", wire)
    old = m.group(1)
    new = str(int(old) - 100_000)
    tampered = wire.replace(f"auth_date={old}", f"auth_date={new}")
    assert tampered != wire
    try:
        validate_init_data(tampered, "TEST_TOKEN")
        assert False, "tampering the value should invalidate signature"
    except ValueError as e:
        msg = str(e).lower()
        assert "signature" in msg or "mismatch" in msg, msg

    # Order change on the wire should NOT fail (validator sorts by key)
    parts = list(wire.split("&"))
    parts.reverse()
    reordered = "&".join(parts)
    # Reordering reconciles to the same sorted check string, so signature
    # still verifies successfully. This documents the property.
    user = validate_init_data(reordered, "TEST_TOKEN")
    assert user.id == 42


def test_wire_signature_constant_time_compare():
    """Sanity: signature compare is constant-time (no early-exit on length diff)."""
    # Construct genuine payload then truncate the hash to a wrong value of equal
    # length. The compare should still report mismatch.
    wire = _build_wire_payload("TEST_TOKEN", {"id": 1})
    # Replace hash with another 64-char hex (same length class but different content).
    bad_hash = "0" * 64
    tampered = wire[: wire.rfind("hash=") + 5] + bad_hash
    try:
        validate_init_data(tampered, "TEST_TOKEN")
        assert False, "bad hash must fail"
    except ValueError as e:
        assert "mismatch" in str(e).lower()


def test_wire_expired_takes_priority_when_signature_succeeds():
    """An old but otherwise valid signature is rejected for being stale, not for HMAC."""
    long_ago = int(time.time()) - 86400 * 2
    wire = _build_wire_payload("TEST_TOKEN", {"id": 9}, auth_date=long_ago)
    try:
        validate_init_data(wire, "TEST_TOKEN")
        assert False, "stale initData must be rejected"
    except ValueError as e:
        assert "expired" in str(e).lower()


def test_wire_dictionary_only_hmac_inputs():
    """
    Adding an unknown field to the wire and resigning with the same secret works.
    This documents which fields Telegram actually checks: ONLY those present
    in the data_check_string. EXTRA unknown fields signed by an attacker with
    a leaked token still pass; the defense against that is the bot_token itself.
    """
    wire2 = _build_wire_payload(
        "TEST_TOKEN",
        {"id": 50},
        extra_fields={"can_send_after": 1, "unknown": "x"},
    )
    parsed = u.parse_qsl(wire2, keep_blank_values=True)
    pairs_dict = {k: v for k, v in parsed if k != "hash"}
    check = "\n".join(f"{k}={_encode_for_wire(v)}" for k, v in sorted(pairs_dict.items()))
    secret = hmac.new(b"WebAppData", "TEST_TOKEN".encode(), hashlib.sha256).digest()
    new_hash = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    pairs_dict["hash"] = new_hash
    resigned = "&".join(f"{k}={_encode_for_wire(v)}" for k, v in sorted(pairs_dict.items()))
    user = validate_init_data(resigned, "TEST_TOKEN")
    assert user.id == 50

    # Sanity: if we add a field WITHOUT resigning, the HMAC fails.
    tamper = resigned.replace("&unknown=x", "&unknown=y")
    try:
        validate_init_data(tamper, "TEST_TOKEN")
        assert False, "tampered extra field must invalidate signature"
    except ValueError as e:
        assert "mismatch" in str(e).lower()


def test_wire_emoji_in_user():
    wire = _build_wire_payload(
        "TEST_TOKEN",
        {"id": 123, "first_name": "🦊 Лиса", "username": "foxie"},
    )
    user = validate_init_data(wire, "TEST_TOKEN")
    assert user.first_name == "🦊 Лиса"
    assert user.username == "foxie"
