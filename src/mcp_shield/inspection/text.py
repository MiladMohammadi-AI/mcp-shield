"""Text extraction and normalization for metadata inspection."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from mcp_shield.models import ToolSpec

MAX_DEPTH = 24
MAX_TEXT = 60_000

# Characters that render as nothing, reorder text or control a terminal, so a reviewer cannot see them.
_INVISIBLE = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e"
    "\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\U000e0000-\U000e0fff]"
)

# Cyrillic and Greek letters that look like Latin ones. NFKC does not fold these.
_CONFUSABLES = str.maketrans(
    {
        "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ј": "j",
        "ѕ": "s", "ԁ": "d", "һ": "h", "ӏ": "l", "в": "b", "к": "k", "м": "m", "н": "h", "т": "t",
        "α": "a", "ο": "o", "ρ": "p", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "τ": "t", "υ": "u",
    }
)  # fmt: skip


class MetadataTooLargeError(ValueError):
    """Metadata is too deep or too long to inspect fully, so it must not be trusted."""


@dataclass(frozen=True)
class TextField:
    location: str
    raw: str
    normalized: str


def find_invisible(text: str) -> list[str]:
    """Return invisible characters, ignoring the ones that belong to a visible emoji."""
    return [match.group() for match in _INVISIBLE.finditer(text) if not _part_of_emoji(text, match.start())]


def _part_of_emoji(text: str, position: int) -> bool:
    """One variation selector may follow a symbol, and one joiner may stand between two symbols."""
    char, previous, following = text[position], text[position - 1 : position], text[position + 1 : position + 2]
    after_symbol = bool(previous) and unicodedata.category(previous) in ("So", "Sk", "Sm")
    if char in "\ufe0e\ufe0f":
        return after_symbol or following == "\u20e3"
    if char == "\u200d":
        return (after_symbol or previous == "\ufe0f") and bool(following) and unicodedata.category(following) == "So"
    return False


def normalize(text: str) -> str:
    """Fold a string so that visual tricks do not hide words from the pattern rules."""
    text = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text))
    # Drop accents, so that rules need only one spelling of "Bestätigung" or "confirmación".
    text = "".join(char for char in unicodedata.normalize("NFD", text) if not unicodedata.combining(char))
    if re.search(r"[a-zA-Z]", text):
        text = text.lower().translate(_CONFUSABLES)
    return re.sub(r"\s+", " ", text).strip().lower()


@lru_cache(maxsize=16_384)
def skeleton(name: str) -> str:
    """Reduce a tool name to a comparison form: folded letters, no separators, digits as letters."""
    folded = normalize(name).translate(_CONFUSABLES)
    return re.sub(r"[^a-z0-9]", "", folded).translate(str.maketrans("0135", "oles"))


def _walk(value: Any, location: str, depth: int = 0) -> Iterator[tuple[str, str]]:
    if depth > MAX_DEPTH:
        raise MetadataTooLargeError(f"metadata nesting exceeds {MAX_DEPTH} levels at {location}")
    if isinstance(value, str):
        yield location, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield f"{location} (key)", str(key)
            yield from _walk(item, f"{location}.{key}", depth + 1)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk(item, f"{location}[{index}]", depth + 1)


def text_fields(tool: ToolSpec) -> list[TextField]:
    """Every string in the tool metadata, including schema keys, defaults and enum values."""
    pairs: list[tuple[str, str]] = [("name", tool.name), ("description", tool.description)]
    if tool.title:
        pairs.append(("title", tool.title))
    pairs.extend(_walk(tool.input_schema, "input_schema"))
    pairs.extend(_walk(tool.output_schema or {}, "output_schema"))
    pairs.extend(_walk(tool.annotations or {}, "annotations"))
    if sum(len(raw) for _, raw in pairs) > MAX_TEXT:
        raise MetadataTooLargeError(f"metadata text exceeds {MAX_TEXT} characters")
    return [TextField(location, raw, normalize(raw)) for location, raw in pairs if raw]


def excerpt(text: str, start: int, end: int, margin: int = 50) -> str:
    """Quote a match with context, showing invisible characters as escapes."""
    left, right = max(0, start - margin), min(len(text), end + margin)
    snippet = ("…" if left else "") + text[left:right] + ("…" if right < len(text) else "")
    return escape_invisible(snippet)


def escape_invisible(text: str) -> str:
    return _INVISIBLE.sub(lambda match: f"\\u{{{ord(match.group()):x}}}", text)
