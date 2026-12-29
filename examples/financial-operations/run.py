"""A refund agent handles small amounts alone and asks a person about large ones. All money is simulated."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import agent, check

TOOL = "finance__issue_refund"


async def main() -> None:
    async with agent("operator", Path(__file__).with_name("config.yaml")) as session:

        def review(approval_id: str, approve: bool) -> None:
            # In a real set-up a person does this in the dashboard's Approval Center.
            session.gateway.approvals.decide(approval_id, reviewer="demo-reviewer", approve=approve)
            print(f"  reviewer: {'approved' if approve else 'rejected'} {approval_id}")

        small = await session.call(TOOL, {"invoice_id": "INV-1003", "amount": 20, "reason": "late delivery"})
        check(small["decision"] == "allow", "a small refund runs without a person")

        large = {"invoice_id": "INV-1002", "amount": 400, "reason": "service outage"}
        held = await session.call(TOOL, large)
        check(held["reason"] == "approval_required", "a large refund is held")
        check(session.executions("issue_refund") == 1, "nothing ran while it was held")
        review(held["approval_id"], approve=True)

        changed = await session.call(TOOL, large | {"amount": 900})
        check(changed["reason"] == "approval_required", "the approval does not cover a different amount")
        check(changed["approval_id"] != held["approval_id"], "the changed call is a separate request")
        review(changed["approval_id"], approve=False)

        done = await session.call(TOOL, large)
        check(done["decision"] == "allow", "the approved refund runs")
        again = await session.call(TOOL, large)
        check(again["reason"] == "approval_required", "the approval cannot be used twice")

        refused = await session.call(TOOL, large | {"amount": 900})
        check(refused["reason"] == "approval_rejected", "the rejected refund stays rejected")
        excessive = await session.call(TOOL, large | {"amount": 5000})
        check(excessive["reason"] == "policy_denied", "an amount above the limit is denied outright")
        check(session.executions("issue_refund") == 2, "the server executed exactly two refunds")
        session.print_audit()


asyncio.run(main())
