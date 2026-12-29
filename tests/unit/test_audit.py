from __future__ import annotations

import csv
import io
import json
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from mcp_shield.audit import AuditEvent, AuditFilter, AuditLog, EventType
from mcp_shield.database import Database


@pytest.fixture
def log(tmp_path: Path) -> Iterator[AuditLog]:
    database = Database(tmp_path / "a.db")
    yield AuditLog(database)
    database.close()


def decided(decision: str, tool: str = "s/t", latency: float = 1.0, **details: object) -> AuditEvent:
    return AuditEvent(
        type=EventType.CALL_DECIDED,
        client_id="agent",
        tool_ref=tool,
        decision=decision,
        reason="policy_denied" if decision == "deny" else "allowed",
        latency_ms=latency,
        details=dict(details),
    )


def test_round_trip_and_redaction(log: AuditLog) -> None:
    event = log.record(decided("allow", arguments={"token": "abc", "city": "Berlin"}))
    stored = log.get(event.event_id)
    assert stored is not None
    assert stored.details == {"arguments": {"token": "[REDACTED]", "city": "Berlin"}}
    assert log.get("missing") is None


def test_filters_search_and_paging(log: AuditLog) -> None:
    for index in range(5):
        log.record(decided("deny" if index % 2 else "allow", tool=f"s/t{index}", note=f"n{index}"))
    assert log.search(AuditFilter(decision="deny"))[1] == 2
    assert log.search(AuditFilter(search="n3"))[1] == 1
    assert log.search(AuditFilter(tool_ref="s/t4", type=EventType.CALL_DECIDED))[1] == 1
    assert log.search(AuditFilter(since=time.time() + 5))[1] == 0
    assert log.search(AuditFilter(until=0))[1] == 0
    page, total = log.search(limit=2, offset=1)
    assert ([event.tool_ref for event in page], total) == (["s/t3", "s/t2"], 5)


def test_search_treats_wildcards_and_quotes_literally(log: AuditLog) -> None:
    log.record(decided("allow", note="100% sure"))
    log.record(decided("allow", note="plain"))
    assert log.search(AuditFilter(search="%"))[1] == 1
    assert log.search(AuditFilter(search="' OR 1=1 --"))[1] == 0


def test_exports(log: AuditLog) -> None:
    log.record(decided("allow", tool="=HYPERLINK(1)"))
    assert json.loads(log.export(AuditFilter(), "json"))[0]["decision"] == "allow"
    row = next(csv.DictReader(io.StringIO(log.export(AuditFilter(), "csv"))))
    assert row["tool_ref"] == "'=HYPERLINK(1)"
    assert row["timestamp"].endswith("+00:00")


def test_overview_and_timeline(log: AuditLog) -> None:
    since = time.time() - 10
    assert log.overview(since)["latency_p50_ms"] is None
    for index, decision in enumerate(["allow", "allow", "deny", "require_approval"]):
        log.record(decided(decision, latency=float(index)))
    overview = log.overview(since)
    assert (overview["total"], overview["allowed"], overview["blocked"], overview["held"]) == (4, 2, 1, 1)
    assert overview["deny_reasons"] == {"policy_denied": 1}
    assert overview["latency_p95_ms"] == 3.0
    assert sum(bucket["allow"] for bucket in log.timeline(since, 4)) == 2


def test_newer_database_is_refused(tmp_path: Path) -> None:
    database = Database(tmp_path / "b.db")
    with database.transaction() as connection:
        connection.execute("PRAGMA user_version=99")
    database.close()
    with pytest.raises(RuntimeError, match="not supported"):
        Database(tmp_path / "b.db")


def test_failed_transaction_rolls_back(tmp_path: Path) -> None:
    database = Database(tmp_path / "c.db")

    def interrupted() -> None:
        with database.transaction() as connection:
            connection.execute("INSERT INTO tool_pins VALUES ('a/b','f','{}',1,'x')")
            raise ValueError("stop")

    with pytest.raises(ValueError, match="stop"):
        interrupted()
    assert database.query("SELECT * FROM tool_pins") == []
    database.close()
