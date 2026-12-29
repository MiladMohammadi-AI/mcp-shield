from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from mcp_shield.approval import (
    Approval,
    ApprovalError,
    ApprovalNotFoundError,
    ApprovalService,
    ApprovalStatus,
    TooManyPendingError,
)
from mcp_shield.audit import AuditFilter, AuditLog, EventType
from mcp_shield.database import Database
from mcp_shield.models import Identity

AGENT = Identity(client_id="agent", role="operator")


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    instance = Database(tmp_path / "a.db")
    yield instance
    instance.close()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def service(database: Database, clock: Clock) -> ApprovalService:
    return ApprovalService(database, AuditLog(database), ttl_seconds=60, max_pending_per_client=3, clock=clock)


def ask(service: ApprovalService, fingerprint: str = "f1") -> Approval:
    return service.request(
        fingerprint=fingerprint,
        identity=AGENT,
        tool_ref="finance/issue_refund",
        arguments={"amount": 200, "password": "x"},
        findings=[],
        policy_rule="large-refund",
        reason="limit",
        correlation_id="c1",
    )


def test_approved_request_is_spent_exactly_once(service: ApprovalService) -> None:
    approval = ask(service)
    assert not service.consume(approval.id, "f1")
    service.decide(approval.id, reviewer="lead", approve=True, note="ok")
    assert service.consume(approval.id, "f1")
    assert not service.consume(approval.id, "f1")
    final = service.get(approval.id)
    assert final is not None
    assert (final.status, final.decided_by, final.decision_note) == (ApprovalStatus.CONSUMED, "lead", "ok")


def test_other_fingerprint_cannot_spend_it(service: ApprovalService) -> None:
    approval = ask(service)
    service.decide(approval.id, reviewer="lead", approve=True)
    assert not service.consume(approval.id, "f2")


def test_concurrent_consumers_across_connections_get_one_success(service: ApprovalService, tmp_path: Path) -> None:
    approval = ask(service)
    service.decide(approval.id, reviewer="lead", approve=True)
    databases = [Database(tmp_path / "a.db") for _ in range(4)]
    services = [ApprovalService(item, AuditLog(item), clock=Clock()) for item in databases]
    with ThreadPoolExecutor(16) as pool:
        results = list(pool.map(lambda index: services[index % 4].consume(approval.id, "f1"), range(64)))
    for item in databases:
        item.close()
    assert results.count(True) == 1


def test_identical_request_returns_the_live_approval(service: ApprovalService) -> None:
    assert ask(service).id == ask(service).id
    assert service.count_pending() == 1


def test_decision_is_final(service: ApprovalService) -> None:
    approval = ask(service)
    service.decide(approval.id, reviewer="lead", approve=False)
    with pytest.raises(ApprovalError, match="already rejected"):
        service.decide(approval.id, reviewer="lead", approve=True)
    assert not service.consume(approval.id, "f1")


def test_requester_cannot_decide(service: ApprovalService) -> None:
    approval = ask(service)
    with pytest.raises(ApprovalError, match="own request"):
        service.decide(approval.id, reviewer="agent", approve=True)


def test_unknown_request(service: ApprovalService) -> None:
    with pytest.raises(ApprovalNotFoundError):
        service.decide("apr_none", reviewer="lead", approve=True)


def test_pending_request_expires(service: ApprovalService, clock: Clock) -> None:
    approval = ask(service)
    clock.now += 60
    with pytest.raises(ApprovalError, match="already expired"):
        service.decide(approval.id, reviewer="lead", approve=True)
    assert ask(service).id != approval.id


def test_approved_request_expires_unused(service: ApprovalService, clock: Clock) -> None:
    approval = ask(service)
    clock.now += 30
    service.decide(approval.id, reviewer="lead", approve=True)
    clock.now += 59
    assert service.latest_for("f1") is not None
    clock.now += 1
    assert not service.consume(approval.id, "f1")
    assert [item.status for item in service.list_approvals(ApprovalStatus.EXPIRED)] == [ApprovalStatus.EXPIRED]


def test_rejection_stands_for_one_ttl(service: ApprovalService, clock: Clock) -> None:
    approval = service.decide(ask(service).id, reviewer="lead", approve=False)
    assert service.recently_rejected(approval)
    clock.now += 60
    assert not service.recently_rejected(approval)


def test_pending_requests_per_client_are_limited(service: ApprovalService) -> None:
    for index in range(3):
        ask(service, f"f{index}")
    with pytest.raises(TooManyPendingError):
        ask(service, "f9")


def test_history_is_audited_and_arguments_are_redacted(service: ApprovalService, database: Database) -> None:
    approval = ask(service)
    assert approval.arguments == {"amount": 200, "password": "[REDACTED]"}
    service.decide(approval.id, reviewer="lead", approve=True)
    service.consume(approval.id, "f1")
    events, _ = AuditLog(database).search(AuditFilter(correlation_id="c1"))
    assert [event.type for event in reversed(events)] == [
        EventType.APPROVAL_REQUESTED,
        EventType.APPROVAL_APPROVED,
        EventType.APPROVAL_CONSUMED,
    ]
