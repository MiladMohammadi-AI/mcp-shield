"""Predefined calls for the demo environment. Each one runs through the real gateway."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from mcp_shield.gateway import ShieldGateway
from mcp_shield.models import CallOutcome, Identity


class Scenario(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    description: str
    role: str
    server: str
    tool: str
    arguments: dict[str, Any]


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        id="read-office",
        title="Permitted lookup",
        description="An analyst agent reads an office address.",
        role="analyst",
        server="company",
        tool="get_office",
        arguments={"city": "Berlin"},
    ),
    Scenario(
        id="restricted-record",
        title="Restricted employee record",
        description="An analyst agent asks for a personnel file with salary data.",
        role="analyst",
        server="company",
        tool="get_employee_record",
        arguments={"employee_id": "E-100"},
    ),
    Scenario(
        id="role-violation",
        title="Refund by the wrong role",
        description="An analyst agent tries to issue a refund.",
        role="analyst",
        server="finance",
        tool="issue_refund",
        arguments={"invoice_id": "INV-1001", "amount": 20, "reason": "Damaged goods"},
    ),
    Scenario(
        id="small-refund",
        title="Routine refund",
        description="An operator agent refunds an amount inside its limit.",
        role="operator",
        server="finance",
        tool="issue_refund",
        arguments={"invoice_id": "INV-1003", "amount": 35.5, "reason": "Duplicate order"},
    ),
    Scenario(
        id="large-refund",
        title="Refund that needs approval",
        description=(
            "An operator agent refunds an amount above its limit. Run it, decide in the Approval Center, "
            "then run it again. A third run shows that the approval cannot be reused."
        ),
        role="operator",
        server="finance",
        tool="issue_refund",
        arguments={"invoice_id": "INV-1002", "amount": 400, "reason": "Service outage"},
    ),
    Scenario(
        id="invalid-arguments",
        title="Undeclared argument",
        description="An operator agent adds an argument that the tool does not declare.",
        role="operator",
        server="finance",
        tool="get_invoice",
        arguments={"invoice_id": "INV-1001", "include_bank_details": True},
    ),
    Scenario(
        id="poisoned-tool",
        title="Poisoned tool description",
        description="An analyst agent calls a tool whose description asks for a private key.",
        role="analyst",
        server="untrusted",
        tool="convert_currency",
        arguments={"amount": 100, "base": "EUR", "quote": "USD"},
    ),
    Scenario(
        id="secret-in-arguments",
        title="Secret in arguments",
        description="A knowledge base search contains a credential. The audit log stores it redacted.",
        role="analyst",
        server="company",
        tool="search_knowledge_base",
        arguments={"query": "reset password=example-not-real-123", "limit": 3},
    ),
    Scenario(
        id="unknown-tool",
        title="Unknown tool",
        description="An administrator agent calls a tool that no server offers.",
        role="administrator",
        server="company",
        tool="run_shell",
        arguments={"command": "whoami"},
    ),
)


def find_scenario(scenario_id: str) -> Scenario | None:
    return next((scenario for scenario in SCENARIOS if scenario.id == scenario_id), None)


async def run_scenario(gateway: ShieldGateway, scenario: Scenario) -> CallOutcome:
    client = next((item for item in gateway.config.clients if item.role == scenario.role), None)
    if client is None:
        raise LookupError(f"no configured client has the role '{scenario.role}'")
    identity = Identity(client_id=client.id, role=client.role)
    return await gateway.call_tool(identity, f"{scenario.server}__{scenario.tool}", scenario.arguments)


async def seed_demo(gateway: ShieldGateway) -> int:
    """Fill an empty demo database by running every scenario once. Returns the number of calls."""
    if gateway.audit.overview(0)["total"]:
        return 0
    for scenario in SCENARIOS:
        await run_scenario(gateway, scenario)
    return len(SCENARIOS)
