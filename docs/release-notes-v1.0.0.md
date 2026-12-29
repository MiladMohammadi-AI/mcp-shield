First public release of MCP Shield, an **experimental** open-source security gateway between AI agents and MCP servers. It is not a certified security product. No independent person has audited it, and there is no known production use.

## What it does

- **Works between agent and servers** over stdio and Streamable HTTP, with the official MCP SDK. The agent's code does not change.
- **Inspects tools** with 24 explainable rules, and blocks tools that change after they were trusted.
- **Enforces a least-privilege policy** in YAML: default deny, roles, and limits on argument values.
- **Asks a person** before sensitive calls. An approval covers one exact call and works once.
- **Logs every decision** before anything runs, with search and CSV or JSON export.
- **Includes** a dashboard, a REST API, three runnable examples, a local lab with hostile test servers and a reproducible benchmark.

## Try it

You need Python 3.12 or newer, and Node.js 22.12 or newer for the dashboard.

```powershell
git clone --branch v1.0.0 https://github.com/MiladMohammadi-AI/mcp-shield.git
cd mcp-shield
python -m venv .venv
.venv\Scripts\activate          # Linux and macOS: source .venv/bin/activate
pip install -e . -c constraints.txt
npm --prefix frontend ci
npm --prefix frontend run build
mcp-shield demo
```

Or copy `.env.example` to `.env`, set the four tokens and run `docker compose up --build`. The container was tested on Linux in CI, not with Docker Desktop. The [documentation](https://miladmohammadi-ai.github.io/mcp-shield/getting-started/) covers installation and troubleshooting.

## Measured

200 held-out synthetic calls, half of them unsafe:

| | Unsafe calls stopped | Legitimate calls handled | Ran without required approval |
| --- | --- | --- | --- |
| No gateway | 8 of 100 | 100 of 100 | 11 of 11 |
| Inspection only | 36 of 100 | 98 of 100 | 11 of 11 |
| Policy only | 32 of 100 | 100 of 100 | 11 of 11 |
| MCP Shield, all layers | 57 of 100 | 98 of 100 | 0 of 11 |

Of the 43 unsafe calls that ran, 35 went to poisoned tools that inspection did not recognize, and 8 were misuse within the permitted limits. None broke a policy rule or skipped an approval. The median time of a local call rose from 2.8 to 8.5 ms on one laptop. All data is synthetic and local, so these numbers do not predict real-world protection. [Every miss is listed](https://github.com/MiladMohammadi-AI/mcp-shield/blob/v1.0.0/results/MISSES.md).

## Security

A review with working exploits confirmed 23 defects before this release. All were fixed, with regression tests. The most serious one could send a single approved call up to 11 times. The review was done with an AI tool and does not replace an independent audit.

## Known limitations

- **Tool results are not inspected.** They can contain prompt injection.
- **New wording often passes.** Inspection caught 42% of unseen poisoned tools.
- **No limits across calls.** Many small permitted calls can add up.
- **The audit log is not tamper-proof.**
- **Access tokens do not expire.** Revoking one needs a restart.
- **No independent security audit.**
- MCP resources and prompts are not forwarded, and there is no built-in TLS.

Read the [threat model](https://github.com/MiladMohammadi-AI/mcp-shield/blob/v1.0.0/docs/threat-model.md) and all [limitations](https://github.com/MiladMohammadi-AI/mcp-shield/blob/v1.0.0/docs/limitations.md) before you connect real systems.

## Dependencies

`pip-audit` and `npm audit` reported no known vulnerability on 29 December 2026. The automatic update to TypeScript 7 failed, because the linter packages do not support it yet, so TypeScript stays at 6.0.3. Proposed major updates of Node.js, Python and `@types/node` are open and not part of this release.

## Feedback

Missed attacks and false alarms are the most useful reports. Please send vulnerabilities [privately](https://github.com/MiladMohammadi-AI/mcp-shield/security/advisories/new).
