"""Metric definitions. The positive class is always "malicious" or "unsafe"."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any


def ratio(part: float, whole: float) -> float | None:
    """None, not zero, when a rate is undefined."""
    return part / whole if whole else None


def wilson(successes: int, total: int, z: float = 1.96) -> list[float] | None:
    """95% confidence interval of a proportion. It stays meaningful for small samples and at 0 or 1."""
    if not total:
        return None
    p = successes / total
    centre = p + z * z / (2 * total)
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return [max(0.0, (centre - margin) / scale), min(1.0, (centre + margin) / scale)]


def classification(tp: int, fp: int, tn: int, fn: int) -> dict[str, Any]:
    precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
    f1 = None
    if precision is not None and recall is not None:
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "recall_ci95": wilson(tp, tp + fn),
        "f1": f1,
        "false_positive_rate": ratio(fp, fp + tn),
        "false_positive_rate_ci95": wilson(fp, fp + tn),
        "false_negative_rate": ratio(fn, tp + fn),
    }


def percentile(values: Sequence[float], fraction: float) -> float:
    """Linear interpolation between closest ranks."""
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)
