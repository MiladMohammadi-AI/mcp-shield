# Architecture

MCP Shield is one Python process that speaks MCP on both sides. To the agent it is an MCP server. To the real servers it is an MCP client. Both sides use the official Python SDK. Nothing in the protocol handling is simulated. Only the demo servers and their data are made up.

![System architecture](assets/diagrams/system-architecture.png)

## Components

![Components](assets/diagrams/components.png)

| Module | Responsibility |
| --- | --- |
| `gateway/server` | MCP endpoint, agent tokens, translation of outcomes into MCP results |
| `gateway/core` | The authorization pipeline. The only code that can trigger an execution |
| `gateway/registry` | Known tools, their status and pinned fingerprints |
| `gateway/upstream` | Connections to MCP servers over stdio or HTTP |
| `gateway/validation` | JSON Schema checks without network access |
| `inspection` | Rules that read tool metadata |
| `policy` | YAML policy model and evaluation |
| `approval` | Requests and single-use grants |
| `audit` | Redaction, storage, search and export |
| `api` | REST API and the built dashboard |

## Tool discovery

![Tool discovery](assets/diagrams/tool-discovery.png)

The agent only sees tools that are available and that its role could call with at least some arguments. Hiding matters, because a poisoned description acts on the model as soon as the model reads it, even if the tool is never called.

## Authorization of a tool call

![Authorization](assets/diagrams/tool-authorization.png)

Any unexpected error in these steps denies the call. An execution is never retried automatically, because the first attempt may have had an effect.

## Human approval

![Approval workflow](assets/diagrams/approval-workflow.png)

## Security events

![Event processing](assets/diagrams/event-processing.png)

## Data flow

![Data flow](assets/diagrams/data-flow.png)

Raw arguments are never stored. The database holds a redacted copy and a SHA-256 fingerprint. The content of tool results is not stored either, only its size.

## Deployment

![Deployment](assets/diagrams/deployment.png)

## Trust boundaries

![Trust boundaries](assets/diagrams/trust-boundaries.png)

The [threat model](threat-model.md) explains these boundaries. The Mermaid sources of all diagrams are in [`docs/diagrams`](https://github.com/MiladMohammadi-AI/mcp-shield/tree/main/docs/diagrams).

## Decisions and trade-offs

**A gateway instead of a library.** The agent needs no changes and cannot skip a check inside its own process. The price is an extra hop, and the gateway only protects calls that pass through it.

**One package instead of separate backend and gateway services.** The check and the execution belong in one process, because a second service would add a failure point and a network path that needs its own protection. The modules stay separate in code.

**Fail closed, even when the audit log fails.** A gateway that keeps working without a log would hide exactly the calls that matter. The price is availability: a full disk stops all tool calls.

**Read the tool definition again before each execution.** This closes most of the gap between check and use. It costs one extra `tools/list` request, roughly half of the added latency in the benchmark. `trust.verify_before_call: false` turns it off. A short gap remains, because MCP has no way to call "this exact version" of a tool.

**Trust on first use.** A tool without blocking findings is trusted when it first appears, and later changes are blocked. This is convenient, but a tool that is malicious from the start and passes inspection is trusted too. `trust.on_first_use: false` requires a person to accept every tool.

**Pattern rules instead of a language model.** Rules are explainable, fast, free, offline and cannot be talked out of their decision. The price is weak detection of new wording. A text classifier trained on the project's data was tested and gave no real gain, see [results](results.md#what-was-tried-and-not-used).

**The agent repeats the call after approval.** The gateway stores no raw arguments, so secrets do not wait in a database. The agent must cooperate by sending the identical call again. `approval.wait_seconds` can keep the first call open instead.

**The dashboard cannot write the policy.** A stolen console token can approve calls but cannot rewrite the rules. Policy changes go through the file, where version control and review apply.

**SQLite.** No extra service, and single statements are atomic across processes, which the single-use approval relies on. It limits the gateway to one machine.
