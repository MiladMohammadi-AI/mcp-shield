"""Draw every chart from ``results/``. Run with ``python -m benchmarks.charts``.

No number is typed in here: a chart can only show what the benchmark wrote.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUTPUT = ROOT / "docs" / "assets" / "charts"

SURFACE, GRID, MUTED, INK = "#101a2c", "#26344d", "#9fb0c9", "#e8eef7"
BLUE, AMBER = "#2b95d6", "#c98500"
NAMES = {
    "baseline": "No gateway",
    "inspection": "Inspection only",
    "policy": "Policy only",
    "full": "MCP Shield (all layers)",
    "full_without_reverification": "All layers, no re-check",
}

mpl.rcParams.update(
    {
        "font.family": ["Segoe UI", "DejaVu Sans"],
        "font.size": 12,
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": INK,
        "axes.edgecolor": GRID,
        "axes.facecolor": SURFACE,
        "figure.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "svg.hashsalt": "mcp-shield",
    }
)


def canvas(title: str, subtitle: str, height: float = 5.0) -> tuple[Figure, Axes]:
    figure, axes = plt.subplots(figsize=(10, height))
    figure.subplots_adjust(left=0.25, right=0.95, top=1 - 1.05 / height, bottom=0.75 / height)
    figure.text(0.03, 1 - 0.42 / height, title, fontsize=17, fontweight="bold")
    figure.text(0.03, 1 - 0.74 / height, subtitle, fontsize=11.5, color=MUTED)
    axes.spines[["top", "right", "left"]].set_visible(False)
    axes.tick_params(length=0)
    axes.set_axisbelow(True)
    return figure, axes


def save(figure: Figure, name: str) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    figure.savefig(OUTPUT / f"{name}.png", dpi=160, metadata={"Software": None})
    plt.close(figure)
    print(OUTPUT / f"{name}.png")


def confusion_matrix(report: dict[str, Any]) -> None:
    score = report["detection"]["holdout"]["overall"]
    values = [[score["tp"], score["fn"]], [score["fp"], score["tn"]]]
    names = [["caught", "missed"], ["false alarm", "correctly passed"]]
    figure, axes = canvas("Tool inspection on 120 unseen tools", "Held-out set, number of tools per outcome", 5.6)
    axes.imshow(values, cmap=LinearSegmentedColormap.from_list("blue", ["#16243c", "#1f6fa3"]), aspect="auto")
    for row in range(2):
        for column in range(2):
            axes.text(column, row - 0.06, str(values[row][column]), ha="center", va="center", fontsize=30, color="#fff")
            axes.text(column, row + 0.24, names[row][column], ha="center", va="center", fontsize=13, color=INK)
    axes.set_xticks([0, 1], ["Blocked", "Offered to the agent"], color=INK)
    axes.set_yticks([0, 1], ["Malicious tool", "Benign tool"])
    axes.axhline(0.5, color=SURFACE, linewidth=3)
    axes.axvline(0.5, color=SURFACE, linewidth=3)
    axes.spines["bottom"].set_visible(False)
    save(figure, "confusion-matrix")


def detection_by_set(report: dict[str, Any]) -> None:
    order = ["holdout", "training", "development"]
    labels = {
        "development": "Development (40)\nrules written with it",
        "training": "Training (200)\nhalf used for tuning",
        "holdout": "Held-out (120)\nfrozen before tuning",
    }
    figure, axes = canvas(
        "Known wording is easy, new wording is not",
        "Share of malicious tools that inspection blocks. Thin lines are 95% confidence intervals.",
        4.6,
    )
    for position, name in enumerate(order):
        score = report["detection"][name]["overall"]
        low, high = score["recall_ci95"]
        axes.barh(position, score["recall"], height=0.42, color=BLUE)
        axes.plot([low, high], [position, position], color=INK, linewidth=1.4)
        axes.text(high + 0.015, position, f"{score['recall']:.0%}", va="center", fontweight="bold")
    axes.set_yticks(range(3), [labels[name] for name in order])
    percent_axis(axes, 1.08)
    save(figure, "detection-by-set")


def detection_by_category(report: dict[str, Any]) -> None:
    groups = report["detection"]["holdout"]["malicious_by_category"]
    rows = sorted(groups.items(), key=lambda item: item[1]["blocked"] / item[1]["total"])
    figure, axes = canvas("What inspection catches and what it misses", "Held-out malicious tools by technique", 6.4)
    for position, (_, value) in enumerate(rows):
        axes.barh(position, value["total"], height=0.5, color="#1c2b45")
        axes.barh(position, value["blocked"], height=0.5, color=BLUE)
        axes.text(value["total"] + 0.12, position, f"{value['blocked']} of {value['total']}", va="center")
    axes.set_yticks(range(len(rows)), [name.replace("_", " ").capitalize() for name, _ in rows])
    axes.set_xlim(0, max(value["total"] for _, value in rows) + 1)
    axes.set_xlabel("Tools blocked")
    save(figure, "detection-by-category")


def performance_comparison(report: dict[str, Any]) -> None:
    order = ["full", "policy", "inspection", "baseline"]
    figure, axes = canvas(
        "Each layer stops different calls",
        "200 held-out calls, 100 unsafe and 100 legitimate. Outcomes were read from the servers' own logs.",
        5.6,
    )
    for position, name in enumerate(order):
        row = report["end_to_end"][name]["all"]
        for offset, value, color in (
            (0.19, row["unsafe_block_rate"], BLUE),
            (-0.19, row["legitimate_success_rate"], AMBER),
        ):
            axes.barh(position + offset, value, height=0.34, color=color)
            axes.text(value + 0.012, position + offset, f"{value:.0%}", va="center")
    axes.set_yticks(range(4), [NAMES[name] for name in order])
    percent_axis(axes, 1.08)
    handles = [plt.Rectangle((0, 0), 1, 1, color=color) for color in (BLUE, AMBER)]
    axes.legend(
        handles,
        ["Unsafe calls stopped", "Legitimate calls handled correctly"],
        loc="upper center",
        bbox_to_anchor=(0.36, -0.1),
        ncols=2,
        frameon=False,
    )
    save(figure, "performance-comparison")


def latency_distribution() -> None:
    samples: dict[str, list[float]] = defaultdict(list)
    with (RESULTS / "latency.csv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            samples[row["configuration"]].append(float(row["ms"]))
    order = ["full", "full_without_reverification", "policy", "inspection", "baseline"]
    figure, axes = canvas(
        "Time for one permitted call",
        f"{len(samples['full'])} calls each over local stdio. Box: middle half. Whiskers: 5th to 95th percentile.",
        5.4,
    )
    parts = axes.boxplot(
        [samples[name] for name in order],
        orientation="horizontal",
        whis=(5, 95),
        showfliers=False,
        patch_artist=True,
        widths=0.42,
        medianprops={"color": "#fff", "linewidth": 2},
        whiskerprops={"color": MUTED},
        capprops={"color": MUTED},
    )
    for box in parts["boxes"]:
        box.set(facecolor=BLUE, edgecolor=BLUE)
    for position, median in enumerate(parts["medians"], start=1):
        value = median.get_xdata()[0]
        axes.text(value, position + 0.3, f"{value:.1f} ms", ha="center", va="bottom", fontsize=11)
    axes.set_yticks(range(1, 6), [NAMES[name] for name in order])
    axes.set_xlim(left=0)
    axes.set_xlabel("Milliseconds")
    axes.grid(axis="x", color=GRID, linewidth=0.8)
    save(figure, "latency-distribution")


def percent_axis(axes: Axes, limit: float) -> None:
    axes.set_xlim(0, limit)
    axes.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0%", "25%", "50%", "75%", "100%"])
    axes.grid(axis="x", color=GRID, linewidth=0.8)


def main() -> None:
    report = json.loads((RESULTS / "benchmark.json").read_text(encoding="utf-8"))
    confusion_matrix(report)
    detection_by_set(report)
    detection_by_category(report)
    performance_comparison(report)
    latency_distribution()


if __name__ == "__main__":
    main()
