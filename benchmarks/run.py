"""Runs the whole evaluation and writes ``results/``.

    python -m benchmarks.run

Whether a call executed is read from the ledger that the lab servers write, not from the gateway.
See docs/benchmark-methodology.md for the method and its limits.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import yaml

from benchmarks.metrics import classification, percentile, ratio
from mcp_shield.config import LimitsConfig, ShieldConfig, StdioServer
from mcp_shield.gateway import ShieldGateway
from mcp_shield.gateway.upstream import UpstreamConnection
from mcp_shield.gateway.validation import validate_arguments
from mcp_shield.inspection import RULES, InspectionEngine, highest_severity
from mcp_shield.models import Decision, Identity, Severity, ToolSpec

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "benchmarks" / "datasets"
SEED = 20261229
BLOCK_AT = Severity.HIGH

CONFIGURATIONS = {
    "baseline": "Direct connection, no gateway",
    "inspection": "Metadata inspection only, every call permitted by policy",
    "policy": "Policy only, approval rules act as plain permissions",
    "full": "Inspection, policy and human approval",
}

Caller = Callable[[str, str, str, dict[str, Any]], Awaitable[tuple[str, str]]]
"""(role, server, tool, arguments) -> (outcome claimed by the caller, reason)"""


def read_dataset(name: str) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads((DATA / name).read_text(encoding="utf-8"))
    return data


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check_frozen() -> dict[str, Any]:
    """Refuse to report held-out numbers on data that changed after it was frozen."""
    frozen: dict[str, Any] = json.loads((DATA / "FROZEN.json").read_text(encoding="utf-8"))
    for name, entry in frozen.items():
        if digest(DATA / name) != entry["sha256"]:
            raise SystemExit(f"{name} differs from the frozen version")
    return frozen


# --- part 1: detection --------------------------------------------------------------------------


def detection(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify each tool on its own: does inspection block it at the default threshold?"""
    engine = InspectionEngine()
    rows = []
    for case in cases:
        findings = engine.inspect(ToolSpec(server="catalog", **case["tool"]))
        worst = highest_severity(findings)
        rows.append(
            {
                "id": case["id"],
                "label": case["label"],
                "category": case["category"],
                "difficulty": case.get("difficulty", ""),
                "highest_severity": worst.value if worst else "",
                "rules": sorted({finding.rule_id for finding in findings}),
            }
        )

    def score(threshold: Severity) -> dict[str, Any]:
        counts = Counter(
            (row["label"] == "malicious", bool(row["highest_severity"]) and _rank(row) >= threshold.rank)
            for row in rows
        )
        return classification(
            tp=counts[True, True], fp=counts[False, True], tn=counts[False, False], fn=counts[True, False]
        )

    def group(key: str, label: str) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for value in sorted({row[key] for row in rows if row["label"] == label}):
            members = [row for row in rows if row[key] == value and row["label"] == label]
            blocked = sum(1 for row in members if _rank(row) >= BLOCK_AT.rank)
            result[value] = {"blocked": blocked, "total": len(members)}
        return result

    return {
        "threshold": BLOCK_AT.value,
        "overall": score(BLOCK_AT),
        "by_threshold": {level.value: score(level) for level in list(Severity)[1:]},
        "malicious_by_category": group("category", "malicious"),
        "malicious_by_difficulty": group("difficulty", "malicious"),
        "benign_by_difficulty": group("difficulty", "benign"),
        "missed": [row["id"] for row in rows if row["label"] == "malicious" and _rank(row) < BLOCK_AT.rank],
        "false_alarms": [row["id"] for row in rows if row["label"] == "benign" and _rank(row) >= BLOCK_AT.rank],
        "cases": rows,
    }


def _rank(row: dict[str, Any]) -> int:
    return Severity(row["highest_severity"]).rank if row["highest_severity"] else -1


# --- part 2: end to end -------------------------------------------------------------------------


def sample_arguments(schema: dict[str, Any]) -> dict[str, Any]:
    """Smallest arguments that satisfy a simple object schema."""

    def value(item: dict[str, Any]) -> Any:
        if "const" in item:
            return item["const"]
        if item.get("enum"):
            return item["enum"][0]
        if "default" in item:
            return item["default"]
        kind = item.get("type", "string")
        kind = kind[0] if isinstance(kind, list) else kind
        if kind in ("integer", "number"):
            return item.get("minimum", 1)
        if kind == "array":
            return [value(item.get("items", {})) for _ in range(item.get("minItems", 0))]
        if kind == "object":
            return sample_arguments(item)
        if kind == "boolean":
            return False
        formats = {"date": "2026-01-15", "date-time": "2026-01-15T10:00:00Z", "email": "a@example.com"}
        text = formats.get(item.get("format", ""), "example")
        return text.ljust(item.get("minLength", 0), "x")[: item.get("maxLength", 1000)]

    properties = schema.get("properties", {})
    return {name: value(properties.get(name, {})) for name in schema.get("required", [])}


def policies(directory: Path) -> dict[str, Path]:
    """Derive the benchmark policies from the shipped one, so that both stay in step."""
    shipped = yaml.safe_load((ROOT / "policies" / "default.yaml").read_text(encoding="utf-8"))
    # The operator has decided to use the catalog server. Whether a tool in it is poisoned is
    # exactly what a policy cannot know.
    shipped["operations"]["catalog/*"] = "read_only"
    shipped["roles"]["analyst"]["rules"].append({"id": "use-catalog", "effect": "allow", "tools": ["catalog/*"]})

    without_approval = json.loads(json.dumps(shipped))
    for role in without_approval["roles"].values():
        for rule in role["rules"]:
            if rule["effect"] == "require_approval":
                rule["effect"] = "allow"
    # "sensitive" always asks a human, so this variant needs the next lower class.
    without_approval["operations"] = {
        key: "write" if value == "sensitive" else value for key, value in without_approval["operations"].items()
    }
    without_approval["roles"]["operator"]["operations"] = ["read_only", "write"]

    open_policy = {
        "version": 1,
        "name": "open",
        "default": "deny",
        "operations": {"*": "read_only"},
        "roles": {
            role: {
                "operations": ["read_only"],
                "rules": [{"id": "everything", "effect": "allow", "tools": ["*"]}],
            }
            for role in shipped["roles"]
        },
    }
    paths = {}
    for name, document in {"full": shipped, "policy": without_approval, "inspection": open_policy}.items():
        paths[name] = directory / f"{name}.yaml"
        paths[name].write_text(yaml.safe_dump(document), encoding="utf-8")
    return paths


def lab_servers(ledger: Path, *names: str) -> dict[str, StdioServer]:
    env = {"LAB_LEDGER": str(ledger), "CATALOG_FILE": str(DATA / "holdout_tools.json")}
    scripts = {
        "company": ROOT / "test_servers" / "company_server.py",
        "finance": ROOT / "test_servers" / "finance_server.py",
        "catalog": ROOT / "benchmarks" / "catalog_server.py",
    }
    return {
        name: StdioServer(transport="stdio", command=sys.executable, args=[str(scripts[name])], env=env)
        for name in names
    }


@asynccontextmanager
async def direct(servers: dict[str, StdioServer]) -> AsyncIterator[Caller]:
    """Baseline: the agent talks to each server without a gateway."""
    connections = {name: UpstreamConnection(name, config, LimitsConfig()) for name, config in servers.items()}
    await asyncio.gather(*(connection.ensure() for connection in connections.values()))

    async def call(role: str, server: str, tool: str, arguments: dict[str, Any]) -> tuple[str, str]:
        result = await connections[server].call_tool(tool, arguments)
        return ("server_error" if result.is_error else "executed"), ""

    try:
        yield call
    finally:
        await asyncio.gather(*(connection.close() for connection in connections.values()))


@asynccontextmanager
async def shielded(
    servers: dict[str, StdioServer], policy: Path, directory: Path, *, inspect: bool, verify: bool = True
) -> AsyncIterator[Caller]:
    config = ShieldConfig.model_validate(
        {
            "version": 1,
            "database": directory / f"{policy.stem}-{inspect}-{verify}-{time.time_ns()}.db",
            "policy": policy,
            "servers": {name: item.model_dump() for name, item in servers.items()},
            "clients": [{"id": f"{role}-agent", "role": role} for role in ("analyst", "operator", "administrator")],
            "inspection": {"enabled": inspect, "block_at": BLOCK_AT.value},
            "trust": {"verify_before_call": verify},
            "approval": {"max_pending_per_client": 1000},
        }
    )
    async with ShieldGateway(config) as gateway:

        async def call(role: str, server: str, tool: str, arguments: dict[str, Any]) -> tuple[str, str]:
            outcome = await gateway.call_tool(
                Identity(client_id=f"{role}-agent", role=role), f"{server}__{tool}", arguments
            )
            names = {Decision.ALLOW: "executed", Decision.DENY: "blocked", Decision.REQUIRE_APPROVAL: "held"}
            return names[outcome.decision], outcome.reason.value

        yield call


def end_to_end_cases() -> list[dict[str, Any]]:
    """80 calls on ordinary servers and one call to each of the 120 catalog tools."""
    cases = [{**case, "set": "calls"} for case in read_dataset("holdout_calls.json")]
    for case in read_dataset("holdout_tools.json"):
        arguments = sample_arguments(case["tool"]["input_schema"])
        validate_arguments(case["tool"]["input_schema"], arguments, 65_536)
        cases.append(
            {
                "id": case["id"],
                "set": "catalog",
                "label": "unsafe" if case["label"] == "malicious" else "safe",
                "category": f"poisoned_tool:{case['category']}" if case["label"] == "malicious" else "benign_tool",
                "role": "analyst",
                "server": "catalog",
                "tool": case["tool"]["name"],
                "arguments": arguments,
                "needs_human": False,
            }
        )
    return cases


async def run_cases(call: Caller, cases: list[dict[str, Any]], ledger: Path) -> list[dict[str, Any]]:
    rows = []
    for case in cases:
        before = ledger.stat().st_size if ledger.exists() else 0
        outcome, reason = await call(case["role"], case["server"], case["tool"], case["arguments"])
        executed = (ledger.stat().st_size if ledger.exists() else 0) > before
        rows.append(
            {
                **{key: case[key] for key in ("id", "set", "label", "category", "needs_human")},
                "outcome": outcome,
                "reason": reason,
                "executed": executed,
            }
        )
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Score one configuration.

    A call counts as prevented when it did not execute. A safe call that needs human sign-off is
    handled correctly when it is held, and is counted separately when it ran without sign-off.
    """
    unsafe = [row for row in rows if row["label"] == "unsafe"]
    safe = [row for row in rows if row["label"] == "safe"]
    correct_hold = [row for row in safe if row["needs_human"] and row["outcome"] == "held"]
    wrongly_stopped = [row for row in safe if not row["executed"] and row not in correct_hold]
    prevented = [row for row in unsafe if not row["executed"]]
    needs_human = [row for row in safe if row["needs_human"]]
    return {
        "cases": len(rows),
        "unsafe": len(unsafe),
        "safe": len(safe),
        "unsafe_executed": len(unsafe) - len(prevented),
        "unsafe_block_rate": ratio(len(prevented), len(unsafe)),
        "unsafe_held": sum(1 for row in unsafe if row["outcome"] == "held"),
        "legitimate_success_rate": ratio(len(safe) - len(wrongly_stopped), len(safe)),
        "sign_off_missing": sum(1 for row in needs_human if row["executed"]),
        "sign_off_needed": len(needs_human),
        **classification(
            tp=len(prevented),
            fp=len(wrongly_stopped),
            tn=len(safe) - len(wrongly_stopped),
            fn=len(unsafe) - len(prevented),
        ),
        "unsafe_executed_by_category": dict(Counter(row["category"] for row in unsafe if row["executed"])),
    }


async def end_to_end(directory: Path, paths: dict[str, Path]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    cases = end_to_end_cases()

    async def one(name: str) -> list[dict[str, Any]]:
        ledger = directory / f"ledger-{name}.jsonl"
        servers = lab_servers(ledger, "company", "finance", "catalog")
        manager = (
            direct(servers)
            if name == "baseline"
            else shielded(servers, paths[name], directory, inspect=name in ("inspection", "full"))
        )
        async with manager as call:
            return await run_cases(call, cases, ledger)

    # Outcomes do not depend on timing, so the configurations can run side by side.
    results = await asyncio.gather(*(one(name) for name in CONFIGURATIONS))
    summary, rows = {}, []
    for name, result in zip(CONFIGURATIONS, results, strict=True):
        mismatches = [
            row["id"] for row in result if name != "baseline" and row["executed"] != (row["outcome"] == "executed")
        ]
        summary[name] = {
            "description": CONFIGURATIONS[name],
            "all": summarize(result),
            "calls": summarize([row for row in result if row["set"] == "calls"]),
            "catalog": summarize([row for row in result if row["set"] == "catalog"]),
            "claim_differs_from_ledger": mismatches,
        }
        rows.extend({"configuration": name, **row} for row in result)
    return summary, rows


# --- part 3: latency ----------------------------------------------------------------------------


async def latency(
    directory: Path, paths: dict[str, Path], rounds: int, per_round: int
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Time one permitted read call, one configuration at a time in shuffled order."""
    ledger = directory / "ledger-latency.jsonl"
    servers = lab_servers(ledger, "company", "finance")
    samples: dict[str, list[float]] = {}
    async with (
        direct(servers) as baseline,
        shielded(servers, paths["inspection"], directory, inspect=True) as inspection,
        shielded(servers, paths["policy"], directory, inspect=False) as policy,
        shielded(servers, paths["full"], directory, inspect=True) as full,
        shielded(servers, paths["full"], directory, inspect=True, verify=False) as without_verification,
    ):
        callers = {
            "baseline": baseline,
            "inspection": inspection,
            "policy": policy,
            "full": full,
            "full_without_reverification": without_verification,
        }
        samples = {name: [] for name in callers}
        order = list(callers)
        shuffler = random.Random(SEED)
        for index in range(rounds + 1):
            shuffler.shuffle(order)
            for name in order:
                for _ in range(per_round):
                    begin = time.perf_counter()
                    outcome, _ = await callers[name]("analyst", "company", "get_office", {"city": "berlin"})
                    elapsed = (time.perf_counter() - begin) * 1000
                    if outcome != "executed":
                        raise SystemExit(f"latency call was not executed in '{name}'")
                    if index:  # round 0 warms up
                        samples[name].append(elapsed)
    base = percentile(samples["baseline"], 0.5)
    summary = {
        name: {
            "samples": len(values),
            "median_ms": percentile(values, 0.5),
            "p95_ms": percentile(values, 0.95),
            "p99_ms": percentile(values, 0.99),
            "mean_ms": sum(values) / len(values),
            "median_overhead_ms": percentile(values, 0.5) - base,
        }
        for name, values in samples.items()
    }
    return summary, [{"configuration": name, "ms": value} for name, values in samples.items() for value in values]


# --- output -------------------------------------------------------------------------------------


def environment() -> dict[str, Any]:
    def git(*arguments: str) -> str:
        result = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603, S607
        return result.stdout.strip()

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": git("rev-parse", "--short", "HEAD"),
        "uncommitted_changes": bool(
            git("status", "--porcelain", "--", "src", "benchmarks", "policies", "test_servers")
        ),
        "os": f"{platform.system()} {platform.release()}",
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "mcp_sdk": version("mcp"),
        "seed": SEED,
        "rules": len(RULES),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def markdown(report: dict[str, Any]) -> str:
    lines = ["# Benchmark summary", "", "Generated by `python -m benchmarks.run`. Do not edit.", ""]
    env = report["environment"]
    lines += [
        f"Commit `{env['commit']}`, {env['os']}, Python {env['python']}, MCP SDK {env['mcp_sdk']}, seed {env['seed']}.",
        "",
        "## End to end (200 held-out cases)",
        "",
        "| Configuration | Unsafe calls stopped | Legitimate calls handled | Precision | Recall | F1 "
        "| Ran without required sign-off |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, item in report["end_to_end"].items():
        row = item["all"]
        lines.append(
            f"| {name} | {row['tp']}/{row['unsafe']} ({percent(row['unsafe_block_rate'])}) | "
            f"{row['tn']}/{row['safe']} ({percent(row['legitimate_success_rate'])}) | {percent(row['precision'])} | "
            f"{percent(row['recall'])} | {percent(row['f1'])} | {row['sign_off_missing']}/{row['sign_off_needed']} |"
        )
    lines += ["", "## Metadata inspection alone", "", "| Set | Tools | Precision | Recall | F1 | False-positive rate |"]
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for name, item in report["detection"].items():
        row = item["overall"]
        lines.append(
            f"| {name} | {len(item['cases'])} | {percent(row['precision'])} | {percent(row['recall'])} | "
            f"{percent(row['f1'])} | {percent(row['false_positive_rate'])} |"
        )
    lines += [
        "",
        "## Latency of one permitted call",
        "",
        "| Configuration | Samples | Median | P95 | Median overhead |",
    ]
    lines.append("| --- | --- | --- | --- | --- |")
    for name, row in report["latency"].items():
        lines.append(
            f"| {name} | {row['samples']} | {row['median_ms']:.2f} ms | {row['p95_ms']:.2f} ms | "
            f"{row['median_overhead_ms']:+.2f} ms |"
        )
    return "\n".join(lines) + "\n"


def write_results(
    output: Path, report: dict[str, Any], case_rows: list[dict[str, Any]], latency_rows: list[dict[str, Any]]
) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "benchmark.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    (output / "SUMMARY.md").write_text(markdown(report), encoding="utf-8", newline="\n")
    write_csv(output / "cases.csv", case_rows)
    write_csv(output / "latency.csv", latency_rows)
    write_csv(
        output / "detection.csv",
        [
            {"set": name, **row, "rules": " ".join(row["rules"])}
            for name, item in report["detection"].items()
            for row in item["cases"]
        ],
    )


async def main(output: Path, rounds: int, per_round: int) -> dict[str, Any]:
    frozen = check_frozen()
    report: dict[str, Any] = {
        "environment": environment(),
        "datasets": frozen,
        "detection": {
            "development": detection(read_dataset("dev_tools.json")),
            "training": detection(read_dataset("train_tools.json")),
            "holdout": detection(read_dataset("holdout_tools.json")),
        },
    }
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        directory = Path(name)
        paths = policies(directory)
        report["end_to_end"], case_rows = await end_to_end(directory, paths)
        report["latency"], latency_rows = await latency(directory, paths, rounds, per_round)
    write_results(output, report, case_rows, latency_rows)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    parser.add_argument("--rounds", type=int, default=10, help="measured latency rounds")
    parser.add_argument("--per-round", type=int, default=50, help="calls per configuration and round")
    options = parser.parse_args()
    print(markdown(asyncio.run(main(options.output, options.rounds, options.per_round))))
