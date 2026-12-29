"""Draw every chart from ``results/`` as SVG. Run with ``python -m benchmarks.charts``.

No number is typed in here: a chart can only show what the benchmark wrote. Only the standard
library is used, so the same results always give the same files.
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from benchmarks.metrics import percentile

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUTPUT = ROOT / "docs" / "assets" / "charts"

SURFACE, TRACK, GRID, MUTED, INK = "#101a2c", "#1c2b45", "#26344d", "#9fb0c9", "#e8eef7"
BLUE, AMBER = "#2b95d6", "#c98500"
WIDTH, LEFT, RIGHT, TOP = 1000, 250, 950, 118
NAMES = {
    "baseline": "No gateway",
    "inspection": "Inspection only",
    "policy": "Policy only",
    "full": "MCP Shield (all layers)",
    "full_without_reverification": "All layers, no re-check",
}


class Chart:
    """A titled dark panel. Values on the horizontal axis run from 0 to ``limit``."""

    def __init__(self, title: str, subtitle: str, height: int, limit: float = 1.0) -> None:
        self.height, self.limit, self.bottom = height, limit, height - 72
        self.parts: list[str] = []
        self.title, self.subtitle = title, subtitle

    def x(self, value: float) -> float:
        return LEFT + (RIGHT - LEFT) * value / self.limit

    def rect(self, x: float, y: float, width: float, height: float, color: str) -> None:
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" fill="{color}"/>')

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str, width: float = 1) -> None:
        self.parts.append(
            f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="{color}" stroke-width="{width}" fill="none"/>'
        )

    def text(
        self,
        x: float,
        y: float,
        text: str,
        size: float = 16,
        color: str = INK,
        anchor: str = "start",
        bold: bool = False,
    ) -> None:
        weight = ' font-weight="700"' if bold else ""
        self.parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}"{weight}>'
            f"{escape(text)}</text>"
        )

    def label(self, y: float, text: str) -> None:
        """Name of a row, left of the axis. A second line is smaller."""
        first, _, second = text.partition("\n")
        self.text(LEFT - 14, y + (-3 if second else 6), first, anchor="end")
        if second:
            self.text(LEFT - 14, y + 17, second, 14, MUTED, "end")

    def axis(self, ticks: dict[float, str], caption: str = "") -> None:
        for value, name in ticks.items():
            self.line(self.x(value), TOP - 10, self.x(value), self.bottom, GRID)
            self.text(self.x(value), self.bottom + 24, name, 14, MUTED, "middle")
        if caption:
            self.text((LEFT + RIGHT) / 2, self.bottom + 52, caption, 15, MUTED, "middle")

    def save(self, name: str) -> None:
        body = "\n".join(self.parts)
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {self.height}" width="{WIDTH}" '
            f'height="{self.height}" role="img" aria-label="{escape(self.title, {chr(34): "&quot;"})}" '
            f"font-family=\"'Segoe UI', system-ui, 'Helvetica Neue', Arial, sans-serif\">\n"
            f'<rect width="{WIDTH}" height="{self.height}" rx="10" fill="{SURFACE}"/>\n'
            f'<text x="30" y="46" font-size="24" font-weight="700" fill="{INK}">{escape(self.title)}</text>\n'
            f'<text x="30" y="76" font-size="16" fill="{MUTED}">{escape(self.subtitle)}</text>\n{body}\n</svg>\n'
        )
        OUTPUT.mkdir(parents=True, exist_ok=True)
        (OUTPUT / f"{name}.svg").write_text(svg, encoding="utf-8", newline="\n")
        print(OUTPUT / f"{name}.svg")


PERCENT = {0: "0%", 0.25: "25%", 0.5: "50%", 0.75: "75%", 1: "100%"}


def confusion_matrix(report: dict[str, Any]) -> None:
    score = report["detection"]["holdout"]["overall"]
    chart = Chart("Tool inspection on 120 unseen tools", "Held-out set, number of tools per outcome", 540)
    rows = (
        ("Malicious tool", ((score["tp"], "caught"), (score["fn"], "missed"))),
        ("Benign tool", ((score["fp"], "false alarm"), (score["tn"], "correctly passed"))),
    )
    largest = max(count for _, cells in rows for count, _ in cells)
    for column, name in enumerate(("Blocked", "Offered to the agent")):
        chart.text(LEFT + 175 + column * 352, 118, name, 16, MUTED, "middle")
    for row, (name, cells) in enumerate(rows):
        top = 136 + row * 190
        chart.label(top + 93, name)
        for column, (count, meaning) in enumerate(cells):
            left = LEFT + column * 352
            chart.rect(left, top, 348, 186, "#16243c")
            chart.parts.append(
                f'<rect x="{left}" y="{top}" width="348" height="186" fill="#1f6fa3" '
                f'fill-opacity="{count / largest:.2f}"/>'
            )
            chart.text(left + 174, top + 98, str(count), 44, "#fff", "middle", bold=True)
            chart.text(left + 174, top + 134, meaning, 18, INK, "middle")
    chart.save("confusion-matrix")


def detection_by_set(report: dict[str, Any]) -> None:
    labels = {
        "development": "Development (40)\nrules written with it",
        "training": "Training (200)\nhalf used for tuning",
        "holdout": "Held-out (120)\nfrozen before tuning",
    }
    chart = Chart(
        "Known wording is easy, new wording is not",
        "Share of malicious tools that inspection blocks. Thin lines are 95% confidence intervals.",
        460,
        1.1,
    )
    chart.axis(PERCENT)
    for index, (name, label) in enumerate(labels.items()):
        score, y = report["detection"][name]["overall"], TOP + 40 + index * 95
        low, high = score["recall_ci95"]
        chart.label(y, label)
        chart.rect(LEFT, y - 22, chart.x(score["recall"]) - LEFT, 44, BLUE)
        chart.line(chart.x(low), y, chart.x(high), y, INK, 2)
        chart.text(chart.x(high) + 10, y + 6, f"{score['recall']:.0%}", 17, bold=True)
    chart.save("detection-by-set")


def detection_by_category(report: dict[str, Any]) -> None:
    groups = report["detection"]["holdout"]["malicious_by_category"]
    rows = sorted(groups.items(), key=lambda item: -item[1]["blocked"] / item[1]["total"])
    most = max(value["total"] for _, value in rows)
    chart = Chart(
        "What inspection catches and what it misses", "Held-out malicious tools by technique", 660, most + 0.8
    )
    chart.axis({value: str(value) for value in range(most + 1)}, "Tools blocked")
    for index, (name, value) in enumerate(rows):
        y = TOP + 22 + index * 46
        chart.label(y, name.replace("_", " ").capitalize())
        chart.rect(LEFT, y - 13, chart.x(value["total"]) - LEFT, 26, TRACK)
        chart.rect(LEFT, y - 13, chart.x(value["blocked"]) - LEFT, 26, BLUE)
        chart.text(chart.x(value["total"]) + 12, y + 6, f"{value['blocked']} of {value['total']}")
    chart.save("detection-by-category")


def performance_comparison(report: dict[str, Any]) -> None:
    chart = Chart(
        "Each layer stops different calls",
        "200 held-out calls, 100 unsafe and 100 legitimate. Outcomes were read from the servers' own logs.",
        600,
        1.1,
    )
    chart.axis(PERCENT)
    for index, name in enumerate(("baseline", "inspection", "policy", "full")):
        row, y = report["end_to_end"][name]["all"], TOP + 45 + index * 100
        chart.label(y, NAMES[name])
        for top, value, color in (
            (y - 34, row["unsafe_block_rate"], BLUE),
            (y + 2, row["legitimate_success_rate"], AMBER),
        ):
            chart.rect(LEFT, top, chart.x(value) - LEFT, 32, color)
            chart.text(chart.x(value) + 10, top + 22, f"{value:.0%}")
    for x, color, meaning in (
        (LEFT, BLUE, "Unsafe calls stopped"),
        (LEFT + 220, AMBER, "Legitimate calls handled correctly"),
    ):
        chart.rect(x, 570, 14, 14, color)
        chart.text(x + 22, 583, meaning, 15)
    chart.save("performance-comparison")


def latency_distribution() -> None:
    samples: dict[str, list[float]] = defaultdict(list)
    with (RESULTS / "latency.csv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            samples[row["configuration"]].append(float(row["ms"]))
    longest = max(percentile(values, 0.95) for values in samples.values())
    step = next(size for size in (1, 2, 5, 10, 20, 50, 100) if longest / size <= 8)
    chart = Chart(
        "Time for one permitted call",
        f"{len(samples['full'])} calls each over local stdio. Box: middle half. Whiskers: 5th to 95th percentile.",
        580,
        longest * 1.04,
    )
    chart.axis({value: str(value) for value in range(0, math.floor(longest) + 1, step)}, "Milliseconds")
    for index, name in enumerate(("baseline", "inspection", "policy", "full_without_reverification", "full")):
        y = TOP + 45 + index * 76
        low, first, median, third, high = (
            chart.x(percentile(samples[name], share)) for share in (0.05, 0.25, 0.5, 0.75, 0.95)
        )
        chart.label(y, NAMES[name])
        chart.line(low, y, high, y, MUTED, 1.5)
        for end in (low, high):
            chart.line(end, y - 8, end, y + 8, MUTED, 1.5)
        chart.rect(first, y - 16, third - first, 32, BLUE)
        chart.line(median, y - 16, median, y + 16, "#fff", 2.5)
        chart.text(median, y - 23, f"{percentile(samples[name], 0.5):.1f} ms", 15, INK, "middle")
    chart.save("latency-distribution")


def main() -> None:
    report = json.loads((RESULTS / "benchmark.json").read_text(encoding="utf-8"))
    confusion_matrix(report)
    detection_by_set(report)
    detection_by_category(report)
    performance_comparison(report)
    latency_distribution()


if __name__ == "__main__":
    main()
