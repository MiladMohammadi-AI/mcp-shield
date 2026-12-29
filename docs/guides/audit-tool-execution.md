# How to audit agent tool execution

After an incident you need to know which agent called which tool, with which arguments, and who allowed it.

**What is recorded.** Each call creates a decision event *before* execution and a completion event afterwards. Both share a correlation ID with the approval they used. An event holds time, client, role, tool, decision, reason, policy rule, redacted arguments, reviewer, outcome and duration. Discovery, trust decisions and policy reloads are recorded as well.

**Search it.** The Audit log page filters by text, event type and decision. The same works through the API:

```powershell
curl -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:8787/api/audit?decision=deny&client_id=support-agent"
```

**Follow one call.** Open an event to see all related ones: request, approval, execution.

**Export it.** `GET /api/audit/export?format=csv` or `format=json`. CSV cells are protected against spreadsheet formulas.

**Look for patterns.** Many `policy_denied` events from one agent mean a wrong policy or a manipulated agent. `metadata_changed` means that a server changed its tools.

**Know the limits.** The log is an ordinary SQLite database and not tamper-proof. Export it regularly to a system that the gateway cannot change. Redaction covers known secret formats and key names only. The content of results is not stored.
