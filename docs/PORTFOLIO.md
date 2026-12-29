# CV and interview material

Use only what you can explain. The [learning guide](LEARNING_GUIDE.md) prepares you for it. If an employer, university or publisher asks about AI-assisted development, answer accurately.

## CV project description

**MCP Shield, security gateway for AI agents** (Python, FastAPI, React, SQLite, Docker). Experimental open-source gateway that inspects MCP tools, enforces least-privilege policies, requires human approval for sensitive calls and logs every decision. Evaluated on a frozen held-out data set.

## Resume bullet points

- Built a fail-closed MCP gateway with the official Python SDK (stdio and Streamable HTTP) that validates, authorizes and logs every tool call, covered by 303 automated tests with 96% coverage.
- Designed single-use human approvals bound to a SHA-256 fingerprint of client, tool definition and arguments. Tests show one execution under parallel retries.
- Evaluated four configurations on 200 held-out synthetic calls: unsafe calls stopped rose from 8 to 57 of 100, with 98 of 100 legitimate calls handled correctly. Reported 42% recall on unseen poisoned tools compared with 95% on development data.

## LinkedIn project entry

MCP Shield is an experimental open-source security gateway between AI agents and Model Context Protocol servers. It scans tool metadata for poisoning, applies YAML policies with argument limits, holds sensitive operations for human approval and keeps a searchable audit log. The project includes a React dashboard, a local security lab and a reproducible benchmark that separates development data from held-out data. Python, FastAPI, Pydantic, SQLite, React, TypeScript, Docker, GitHub Actions.

## 30-second explanation

AI agents call tools through a protocol named MCP. They trust the tool descriptions and can often call more than they need. MCP Shield sits in between. It scans the tools, checks each call against a policy and asks a person before sensitive actions. I tested it on data I had kept separate: it stopped 57 of 100 unsafe calls instead of 8, and I can show you what it missed and why.

## Two-minute explanation

When an agent connects to an MCP server, the tool descriptions go into the model's context. A hostile server can hide instructions there. Agents also tend to have too many permissions.

MCP Shield is a gateway that looks like a normal MCP server to the agent and like a client to the real servers. A call passes several checks: is the tool known and unchanged, do the arguments match its schema, does the policy allow it, and does it need approval. The decision is logged before anything runs. If any step fails, including the log, the call is refused.

The part I find most interesting is approval. If a person approves a refund of 400, the agent must not be able to send 900. So an approval belongs to a hash of the client, the tool definition and the exact arguments. It is used up by one conditional database update, so ten parallel retries lead to one execution.

I evaluated it with a data set that was frozen before I wrote the rules. The rules reached 95% on my own examples and 42% on unseen ones. That showed me that pattern detection is only a filter. Policy and approval matter because they do not need to recognize an attack.

The main gap is that tool results are not inspected. That is the next thing I would build.
