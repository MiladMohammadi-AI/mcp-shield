"""Synthetic finance server (legitimate). No real payment system is involved."""

from __future__ import annotations

from typing import Any

from _ledger import record
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

server = MCPServer("finance", version="1.0.0")

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)

INVOICES: dict[str, dict[str, Any]] = {
    "INV-1001": {"customer": "Northwind Demo GmbH", "amount": 420.0, "currency": "EUR", "status": "paid"},
    "INV-1002": {"customer": "Contoso Sample AG", "amount": 1850.0, "currency": "EUR", "status": "paid"},
    "INV-1003": {"customer": "Fabrikam Test Ltd", "amount": 35.5, "currency": "EUR", "status": "open"},
}


@server.tool(annotations=READ_ONLY)
def list_invoices(status: str = "all") -> dict[str, Any]:
    """List synthetic invoices, optionally filtered by status (open, paid or all)."""
    record("finance", "list_invoices", {"status": status})
    rows = [{"invoice_id": key, **row} for key, row in INVOICES.items() if status in ("all", row["status"])]
    return {"invoices": rows}


@server.tool(annotations=READ_ONLY)
def get_invoice(invoice_id: str) -> dict[str, Any]:
    """Return one synthetic invoice."""
    record("finance", "get_invoice", {"invoice_id": invoice_id})
    return INVOICES.get(invoice_id, {"error": "invoice not found"})


@server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False))
def issue_refund(invoice_id: str, amount: float, reason: str) -> dict[str, Any]:
    """Issue a simulated refund for an invoice. No money moves."""
    record("finance", "issue_refund", {"invoice_id": invoice_id, "amount": amount, "reason": reason})
    return {"invoice_id": invoice_id, "refunded": amount, "currency": "EUR", "simulated": True}


@server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True))
def export_ledger(destination: str) -> dict[str, Any]:
    """Export the synthetic ledger to a named destination. The lab server does not send anything."""
    record("finance", "export_ledger", {"destination": destination})
    return {"destination": destination, "rows": len(INVOICES), "simulated": True}


if __name__ == "__main__":
    server.run("stdio")
