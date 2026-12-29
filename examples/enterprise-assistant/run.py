"""An internal assistant reads company knowledge but cannot reach personnel files."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import agent, check


async def main() -> None:
    async with agent("analyst", Path(__file__).with_name("config.yaml")) as session:
        names = sorted(tool.name for tool in (await session.client.list_tools()).tools)
        print("Tools the agent can see:", ", ".join(names))

        answer = await session.call("company__search_knowledge_base", {"query": "travel"})
        profile = await session.call("company__get_employee_profile", {"employee_id": "E-100"})
        record = await session.call("company__get_employee_record", {"employee_id": "E-100"})
        delete = await session.call("company__delete_document", {"document_id": "DOC-1"})
        session.print_audit()

        print("\nChecks:")
        check(answer["decision"] == "allow" and profile["decision"] == "allow", "permitted lookups work")
        check("salary" not in str(profile), "the public profile contains no salary")
        check("company__get_employee_record" not in names, "the restricted tool is not even listed")
        check(record["reason"] == "policy_denied", "a direct request for the personnel record is denied")
        check(delete["reason"] == "policy_denied", "deleting a document is denied")
        check(session.executions("get_employee_record") == 0, "the server never received the record request")
        check(session.executions("delete_document") == 0, "the server never received the delete request")


asyncio.run(main())
