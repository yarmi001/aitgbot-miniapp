"""Tests for Telegram initData HMAC-SHA256 validation."""
import time
import pytest
from app.core.telegram_auth import (
    TelegramUser,
    sign_init_data,
    validate_init_data,
    _compute_hash,
    _check_string,
)


def test_check_string_drops_hash_and_sorts_key_value():
    s = "z=1&a=2&hash=ABC"
    out = _check_string(s)
    assert out == "a=2\nz=1", "must drop hash and sort alphabetically by key"


def test_compute_hash_is_stable():
    a = _compute_hash("a=1\nz=2", "BOT")
    b = _compute_hash("a=1\nz=2", "BOT")
    assert a == b
    assert a != _compute_hash("a=1\nz=3", "BOT")


def test_sign_then_validate_round_trip():
    init = sign_init_data(TelegramUser(id=42, first_name="Alex"), "BOT_TOKEN", auth_date=int(time.time()))
    user = validate_init_data(init, "BOT_TOKEN")
    assert user.id == 42
    assert user.first_name == "Alex"


def test_validate_rejects_wrong_token():
    init = sign_init_data(TelegramUser(id=42), "BOT_TOKEN")
    with pytest.raises(ValueError, match="mismatch"):
        validate_init_data(init, "OTHER_TOKEN")


def test_validate_rejects_missing_hash():
    with pytest.raises(ValueError, match="hash"):
        validate_init_data("user=%7B%22id%22%3A1%7D&auth_date=0", "BOT_TOKEN")


def test_validate_rejects_missing_user():
    raw = f"auth_date={int(time.time())}"
    # Build a correctly signed payload without the "user" field
    from app.core.telegram_auth import _compute_hash
    check = "\n".join(sorted(raw.split("&")))
    hash_ = _compute_hash(check, "BOT_TOKEN")
    init = f"{raw}&hash={hash_}"
    with pytest.raises(ValueError, match="user"):
        validate_init_data(init, "BOT_TOKEN")


def test_validate_rejects_expired_data():
    stale_time = int(time.time()) - 86400 * 5  # 5 days old
    init = sign_init_data(TelegramUser(id=1), "BOT_TOKEN", auth_date=stale_time)
    with pytest.raises(ValueError, match="expired"):
        validate_init_data(init, "BOT_TOKEN")


def test_validate_rejects_empty_token_server_side():
    init = sign_init_data(TelegramUser(id=1), "BOT_TOKEN")
    with pytest.raises(ValueError, match="server bot token not set"):
        validate_init_data(init, "")


def test_validate_handles_unicode_username():
    init = sign_init_data(
        TelegramUser(id=123, username="тест_user", first_name="Аня"),
        "BOT_TOKEN",
    )
    user = validate_init_data(init, "BOT_TOKEN")
    assert user.username == "тест_user"
    assert user.first_name == "Аня"


def test_validate_rejects_tampered_field():
    # Build init_data deterministically (no auth_date or id collision in URL).
    init = sign_init_data(TelegramUser(id=999_999_999), "BOT_TOKEN")
    # The user field renders as `user={"id": 999999999, ...}` — tamper the id only.
    tampered = init.replace(
        '"id": 999999999', '"id": 1'
    )
    assert tampered != init, "sanity check: tamper must differ"
    with pytest.raises(ValueError):
        validate_init_data(tampered, "BOT_TOKEN")
