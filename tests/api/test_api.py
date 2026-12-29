from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mcp_shield.api import create_app
from mcp_shield.gateway import ShieldGateway
from mcp_shield.playground import SCENARIOS
from mcp_shield.yaml_loader import ConfigurationError
from tests.conftest import OPERATOR, POLICY, ConfigFactory, Ledger

LARGE = {"invoice_id": "INV-1002", "amount": 400, "reason": "outage"}


class Console:
    """Test client that sends one console user's token."""

    def __init__(self, client: TestClient, token: str) -> None:
        self.client = client
        self.headers = {"Authorization": f"Bearer {token}"}

    @property
    def gateway(self) -> ShieldGateway:
        return self.client.app.state.gateway  # type: ignore[attr-defined, no-any-return]

    def get(self, path: str, expect: int = 200, **params: Any) -> Any:
        response = self.client.get(path, headers=self.headers, params=params)
        assert response.status_code == expect, response.text
        return response.json() if "json" in response.headers.get("content-type", "") else response.text

    def post(self, path: str, body: dict[str, Any] | None = None, status: int = 200) -> Any:
        response = self.client.post(path, headers=self.headers, json=body)
        assert response.status_code == status, response.text
        return response.json()

    def call(self, tool: str, arguments: dict[str, Any]) -> Any:
        portal = self.client.portal
        assert portal is not None
        return portal.call(self.gateway.call_tool, OPERATOR, tool, arguments)


@pytest.fixture
def client(make_config: ConfigFactory, tokens: dict[str, str], tmp_path: Path) -> Iterator[TestClient]:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<title>shell</title>")
    (dist / "assets" / "app.js").write_text("1")
    (tmp_path / "secret.txt").write_text("outside")
    policy = tmp_path / "policy.yaml"
    policy.write_text(POLICY.read_text("utf-8"), "utf-8")
    config = make_config("company", "finance", "untrusted", demo=True, dashboard=dist, policy=policy)
    with TestClient(create_app(config, seed=True), base_url="http://localhost") as test_client:
        yield test_client


@pytest.fixture
def lead(client: TestClient, tokens: dict[str, str]) -> Console:
    return Console(client, tokens["LEAD"])


@pytest.mark.security
def test_access_control(client: TestClient, tokens: dict[str, str]) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}
    routes = [
        (method, route.path)
        for route in client.app.routes  # type: ignore[attr-defined]
        for method in getattr(route, "methods", None) or ()
        if route.path.startswith("/api/") and route.path not in ("/api/health", "/api/openapi.json")
        if method in ("GET", "POST")
    ]
    assert len(routes) >= 20
    for method, path in routes:
        for headers in ({}, {"Authorization": f"Bearer {tokens['OPERATOR']}"}):
            assert client.request(method, path, headers=headers).status_code == 401, path

    viewer, reviewer = Console(client, tokens["VIEWER"]), Console(client, tokens["REVIEWER"])
    assert viewer.get("/api/session")["access"] == "viewer"
    viewer.post("/api/approvals/x/approve", {}, 403)
    viewer.post("/api/playground/run", {"id": "read-office"}, 403)
    viewer.post("/api/tools/refresh", status=403)
    reviewer.post("/api/policy/reload", status=403)


@pytest.mark.security
def test_headers_hosts_and_paths(client: TestClient, tokens: dict[str, str]) -> None:
    response = client.get("/")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert client.get("/", headers={"Host": "attacker.example"}).status_code == 400
    assert "shell" in client.get("/approvals").text
    assert client.get("/assets/app.js").text == "1"
    assert client.get("/api/nothing").status_code == 401
    known = {"Authorization": f"Bearer {tokens['VIEWER']}"}
    assert client.get("/api/nothing", headers=known).status_code == 404
    for path in ("/..%2fsecret.txt", "/%2e%2e/secret.txt", "/..%5csecret.txt"):
        assert "outside" not in client.get(path).text


def test_seed_runs_real_calls(lead: Console, ledger: Ledger) -> None:
    overview = lead.get("/api/overview")
    assert overview["calls"]["total"] == len(SCENARIOS)
    assert overview["calls"]["total"] == sum(overview["calls"][key] for key in ("allowed", "blocked", "held"))
    assert overview["pending_approvals"] == 1
    assert overview["tools"]["by_status"]["blocked"] == 3
    assert (
        sum(sum(bucket[key] for key in ("allow", "deny", "require_approval")) for bucket in overview["timeline"]) == 9
    )
    assert len(ledger.calls()) == overview["calls"]["allowed"]


def test_inventory_findings_and_trust(lead: Console) -> None:
    tools = {tool["ref"]: tool for tool in lead.get("/api/tools")}
    poisoned = tools["untrusted/convert_currency"]
    assert poisoned["status"] == "blocked"
    assert tools["finance/issue_refund"]["roles"] == ["operator", "administrator"]
    assert {item["rule_id"] for item in lead.get("/api/findings")} >= {"INJ-003", "DEC-001"}
    assert lead.get("/api/rules")
    path = "/api/tools/untrusted/convert_currency/trust"
    lead.post(path, {"fingerprint": "0" * 64}, 409)
    lead.post(path, {"fingerprint": "nonsense"}, 422)
    lead.post("/api/tools/untrusted/nope/trust", {"fingerprint": "0" * 64}, 404)
    assert lead.post(path, {"fingerprint": poisoned["fingerprint"]})["trusted_by"] == "lead"
    assert lead.post("/api/tools/refresh")["errors"] == {}


def test_approval_workflow(lead: Console, ledger: Ledger) -> None:
    pending = lead.get("/api/approvals", status="pending")
    assert [item["arguments"]["amount"] for item in pending] == [400]
    path = f"/api/approvals/{pending[0]['id']}"
    assert lead.post(f"{path}/approve", {"note": "checked"})["decided_by"] == "lead"
    lead.post(f"{path}/reject", {}, 409)
    lead.post("/api/approvals/none/approve", {}, 404)
    before = len(ledger.calls("issue_refund"))
    assert lead.post("/api/playground/run", {"id": "large-refund"})["reason"] == "approved"
    assert lead.post("/api/playground/run", {"id": "large-refund"})["reason"] == "approval_required"
    assert len(ledger.calls("issue_refund")) == before + 1


def test_audit_search_detail_and_export(lead: Console) -> None:
    page = lead.get("/api/audit", type="tool_call.decided", decision="deny", limit=2)
    assert page["total"] >= 4
    assert len(page["events"]) == 2
    detail = lead.get(f"/api/audit/{page['events'][0]['event_id']}")
    assert detail["event"] in detail["related"]
    lead.get("/api/audit/none", 404)
    lead.get("/api/audit", 422, limit=0)
    assert lead.get("/api/audit/export", format="json", search="example-not-real") == []
    assert lead.get("/api/audit/export", format="csv").startswith("seq,timestamp,event_id")


def test_policy_endpoints(lead: Console, tmp_path: Path) -> None:
    policy = lead.get("/api/policy")
    assert policy["policy"]["name"] == "demo-company"
    row = next(item for item in policy["matrix"] if item["tool_ref"] == "finance/issue_refund")
    assert row["roles"] == {"analyst": False, "operator": True, "administrator": True}

    assert lead.post("/api/policy/validate", {"text": policy["source"]})["valid"]
    assert "default" in lead.post("/api/policy/validate", {"text": "version: 1"})["error"]
    call = {"role": "operator", "tool_ref": "finance/issue_refund", "arguments": LARGE}
    assert lead.post("/api/policy/simulate", call)["decision"] == "require_approval"
    draft = policy["source"].replace("max: 50 }", "max: 500 }")
    assert lead.post("/api/policy/simulate", call | {"text": draft})["decision"] == "allow"
    lead.post("/api/policy/simulate", call | {"text": "nonsense"}, 422)
    assert lead.post("/api/policy/simulate", call)["decision"] == "require_approval"

    (tmp_path / "policy.yaml").write_text(draft, "utf-8")
    assert lead.post("/api/policy/reload")["name"] == "demo-company"
    assert lead.post("/api/policy/simulate", call)["decision"] == "allow"
    (tmp_path / "policy.yaml").write_text("version: 9", "utf-8")
    lead.post("/api/policy/reload", status=422)
    assert lead.post("/api/policy/simulate", call)["decision"] == "allow"


def test_system_benchmark_and_playground(lead: Console) -> None:
    system = lead.get("/api/system")
    assert {server["id"]: server["connected"] for server in system["servers"]} == {
        "company": True,
        "finance": True,
        "untrusted": True,
    }
    lead.get("/api/benchmark", 404)
    assert len(lead.get("/api/playground")) == len(SCENARIOS)
    lead.post("/api/playground/run", {"id": "none"}, 404)


def test_playground_needs_demo_mode(make_config: ConfigFactory, tokens: dict[str, str], tmp_path: Path) -> None:
    results = tmp_path / "benchmark.json"
    results.write_text('{"ok": true}')
    app = create_app(make_config("notes", benchmark_results=results), seed=True)
    with TestClient(app, base_url="http://localhost") as test_client:
        console = Console(test_client, tokens["LEAD"])
        console.get("/api/playground", 404)
        assert console.get("/api/benchmark") == {"ok": True}
        assert "not built" in console.get("/")
        assert console.get("/api/overview")["calls"]["total"] == 0


@pytest.mark.security
def test_tokens_must_be_present_long_and_distinct(
    make_config: ConfigFactory, tokens: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    config = make_config("notes")
    monkeypatch.setenv("T_LEAD", "short")
    with pytest.raises(ConfigurationError, match="T_LEAD must hold"):
        create_app(config)
    monkeypatch.setenv("T_LEAD", tokens["OPERATOR"])
    with pytest.raises(ConfigurationError, match="repeats"):
        create_app(config)
    monkeypatch.delenv("T_LEAD")
    with pytest.raises(ConfigurationError, match="T_LEAD"):
        create_app(config)
    app = create_app(config.model_copy(update={"demo": True}))
    assert len(app.state.generated_tokens["lead"]) >= 40
