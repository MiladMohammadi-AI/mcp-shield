from __future__ import annotations

from typing import Any

import pytest

from mcp_shield.audit.redaction import MASK, is_sensitive_key, redact

# Assembled at run time so that secret scanners do not flag this file.
SECRETS = [
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "ghp_" + "a1B2" * 9,
    "sk-" + "test" * 6,
    "xoxb-" + "1234567890-abcdef",
    "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0In0" + "." + "c2lnbmF0dXJl",
    "Bearer " + "abcdef0123456789",
    "-----BEGIN PRIVATE KEY-----\n" + "MIIB" * 8 + "\n-----END PRIVATE KEY-----",
    "password=" + "hunter2hunter2",
    "4111 1111 1111 1111",
]


@pytest.mark.parametrize("secret", SECRETS)
def test_known_formats_are_removed_from_text(secret: str) -> None:
    result = redact(f"before {secret} after")
    assert secret not in result
    assert MASK in result
    assert result.startswith("before ")


@pytest.mark.parametrize(
    "key",
    ["password", "apiKey", "API-KEY", "client_secret", "accessToken", "Authorization", "card_number", "db_password"],
)
def test_values_under_sensitive_keys_are_removed(key: str) -> None:
    assert redact({key: "anything", "nested": [{key: 5}]}) == {key: MASK, "nested": [{key: MASK}]}


@pytest.mark.parametrize("key", ["keyboard", "tokenizer", "pinned", "secretary", "city", "passenger"])
def test_ordinary_keys_are_kept(key: str) -> None:
    assert not is_sensitive_key(key)


@pytest.mark.parametrize("value", ["Order 1234567890123", "DOC-1", 42, 3.5, None, True, "https://example.com/a"])
def test_ordinary_values_are_kept(value: Any) -> None:
    assert redact(value) == value


def test_url_credentials_and_card_numbers_as_integers() -> None:
    assert redact("postgres://app:s3cret@db/x") == f"postgres://{MASK}@db/x"
    assert redact(4111111111111111) == MASK


def test_secret_in_a_key_is_removed() -> None:
    assert "AKIA" not in str(redact({SECRETS[0]: 1}))


def test_invisible_characters_are_shown_to_reviewers() -> None:
    assert redact("a\u202eb") == "a\\u{202e}b"


def test_long_and_deep_values_are_cut() -> None:
    assert len(redact("x " * 5000)) < 2100
    deep: Any = "x"
    for _ in range(50):
        deep = [deep]
    assert "TRUNCATED" in str(redact(deep))
