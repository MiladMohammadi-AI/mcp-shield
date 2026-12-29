# Acceptance criteria

Every criterion is checkable. The verdict and evidence for each ID are recorded in [FINAL_REPORT.md](FINAL_REPORT.md).

| ID | Criterion |
| --- | --- |
| GW-1 | An official MCP SDK client can list and call tools through the gateway over stdio and over Streamable HTTP |
| GW-2 | Unknown tools, unknown clients, invalid configuration and internal errors never lead to execution |
| GW-3 | Arguments are validated against the tool's JSON Schema before policy evaluation, with no network access |
| GW-4 | A tool whose metadata changed after it was trusted is blocked until a reviewer accepts the change |
| IN-1 | Every finding has rule ID, category, severity, strength, tool, evidence, explanation and recommendation |
| IN-2 | Each rule has a positive and a negative unit test |
| PO-1 | Default deny, allowlist, denylist, roles, argument limits, read-only, sensitive and approval rules work from YAML |
| PO-2 | Changing only the YAML file changes an authorization outcome |
| AP-1 | An approval is bound to client, tool, exact arguments and tool metadata |
| AP-2 | An approval executes at most once, including under concurrent retries |
| AP-3 | Rejected, expired and pending requests never reach the upstream server |
| AP-4 | An agent credential cannot approve, and a requester cannot approve its own request |
| AU-1 | Events hold the required fields, can be searched, filtered and exported to JSON and CSV |
| AU-2 | Known secret formats and sensitive keys are redacted before storage |
| UI-1 | All nine dashboard areas work against live data, with loading, empty and error states |
| UI-2 | The dashboard is usable at 390 px and 1440 px width |
| EX-1 | Three examples run with one command each and check their own results |
| BM-1 | One command regenerates all benchmark data and one command regenerates all charts from it |
| BM-2 | Detection is measured on a held-out set that was frozen before rule tuning, failures included |
| QA-1 | Ruff, mypy strict, ESLint, TypeScript, backend tests and frontend tests pass |
| QA-2 | Branch coverage of the core backend is at least 85% |
| QA-3 | No known vulnerable dependency and no committed secret |
| DO-1 | `docker compose up --build` starts a healthy stack |
| DO-2 | A clean checkout installs and runs on Windows with the documented commands |
| DX-1 | README, documentation site, learning guide and marketing assets exist and match measured results |
