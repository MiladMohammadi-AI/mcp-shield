"""Removes secrets from values before they are stored or shown.

Redaction works on known formats and on key names. It cannot recognize an arbitrary secret that
has no distinctive format and sits under an ordinary key.
"""

from __future__ import annotations

import re
from typing import Any

from mcp_shield.inspection.text import escape_invisible

MASK = "[REDACTED]"
_MAX_STRING = 2000
_MAX_DEPTH = 20

_SENSITIVE_KEY = re.compile(
    r"(?:^|_)(?:password|passwd|passphrase|pwd|secret|token|api_?key|access_?key|private_?key|client_?secret|"
    r"credentials?|authorization|cookie|session_?id|ssn|national_id|card_?number|cvv|cvc|iban|pin)(?:$|_)"
)
_VALUE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
        r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*",
        r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
        r"\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b",
        r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}",
        r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}",
        r"\bAIza[A-Za-z0-9_-]{35}",
        r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}",
        r"(?i)\bauthorization\\?[\"']?\s{0,5}[=:]\s{0,5}\\?[\"']?(?:basic|digest|negotiate|token|apikey)\s+[^\"'\r\n]+",
        # name=value in free text, also DB_PASSWORD=..., ?access_token=... and quoted JSON
        r"(?i)(?:password|passwd|passphrase|secret|token|credential|(?:api|access|private)[_-]?key)(?:[_-][\w-]{0,40})?"
        r"\\?[\"']?\s{0,5}[=:]\s{0,5}(?:\\?\"[^\"]*|\\?'[^']*|[^\s,;&\"']{4,})",
        r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)",
    )
)
_CARD = re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])")


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        number = int(char)
        if index % 2:
            number = number * 2 - 9 if number > 4 else number * 2
        total += number
    return total % 10 == 0


def redact_text(text: str) -> str:
    for pattern in _VALUE_PATTERNS:
        text = pattern.sub(MASK, text)
    return _CARD.sub(lambda hit: MASK if _luhn(re.sub(r"\D", "", hit.group())) else hit.group(), text)


def is_sensitive_key(key: str) -> bool:
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", key).lower()
    return _SENSITIVE_KEY.search(re.sub(r"[^a-z0-9]+", "_", snake)) is not None


def redact(value: Any, depth: int = 0) -> Any:
    """Return a copy that is safe to store and to show to a reviewer."""
    if depth > _MAX_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            name = shown = escape_invisible(redact_text(str(key)))
            count = 1
            while shown in result:  # two masked names must stay two entries
                count += 1
                shown = f"{name} ({count})"
            sensitive = is_sensitive_key(str(key)) and item not in (None, "")
            result[shown] = MASK if sensitive else redact(item, depth + 1)
        return result
    if isinstance(value, list | tuple):
        return [redact(item, depth + 1) for item in value]
    if isinstance(value, str):
        text = escape_invisible(redact_text(value))
        return text if len(text) <= _MAX_STRING else f"{text[:_MAX_STRING]}… [{len(text)} characters]"
    if isinstance(value, int) and not isinstance(value, bool):
        digits = str(abs(value))
        return MASK if 13 <= len(digits) <= 19 and _luhn(digits) else value
    return value
