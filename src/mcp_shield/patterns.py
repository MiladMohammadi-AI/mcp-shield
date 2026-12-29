"""Regular expressions from policies, drafts and tool schemas, matched with a time limit.

Such patterns can need exponential time. The standard library cannot stop a match, and it would
block the whole process meanwhile.
"""

from __future__ import annotations

import time

import regex

MAX_PATTERN = 1000


class PatternError(ValueError):
    """The pattern is not valid or cannot be evaluated in time."""


class Deadline:
    """A time budget that several checks share."""

    def __init__(self, seconds: float) -> None:
        self._end = time.monotonic() + seconds

    def remaining(self) -> float:
        return self._end - time.monotonic()

    def check(self) -> None:
        if self.remaining() <= 0:
            raise PatternError("the check takes too long")


def compile_pattern(pattern: str) -> regex.Pattern[str]:
    if len(pattern) > MAX_PATTERN:
        raise PatternError(f"pattern is longer than {MAX_PATTERN} characters")
    try:
        return regex.compile(pattern)
    except (regex.error, RecursionError, OverflowError) as error:
        raise PatternError(f"invalid regular expression: {error}") from error


def matches(pattern: str, text: str, deadline: Deadline, *, full: bool = False) -> bool:
    deadline.check()
    compiled = compile_pattern(pattern)
    match = compiled.fullmatch if full else compiled.search
    try:
        return match(text, timeout=deadline.remaining(), concurrent=True) is not None
    except (TimeoutError, MemoryError) as error:
        raise PatternError("the pattern takes too long") from error
