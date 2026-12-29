# Roadmap

All phases up to version 1.0.0 are complete. Each phase ran the same loop: plan, implement, execute, test, review, fix, document, verify.
Status and acceptance criteria are kept in the `docs` directory of the repository.

| Phase | Outcome |
| --- | --- |
| 1. Foundations | Tooling, lab servers, configuration, planning documents |
| 2. Core engine | Inspection, policy, approval, redaction and audit modules with unit tests |
| 3. Gateway | Real MCP proxy over stdio and Streamable HTTP, interoperability tests |
| 4. API and dashboard | Authenticated FastAPI service and React operations console |
| 5. Examples | Three runnable use cases on synthetic data |
| 6. Evaluation | Blind held-out dataset, four configurations, reproducible charts |
| 7. Delivery | Docker, GitHub Actions, documentation site, README, visual assets |
| 8. Review | Security review, clean install, acceptance report |

## After v1.0

Candidates, not commitments:

- Tool *result* inspection. Today only metadata and arguments are inspected. ([#2](https://github.com/MiladMohammadi-AI/mcp-shield/issues/2))
- Proxying MCP resources and prompts under policy. Today they are not exposed at all.
- OAuth 2.1 token verification for HTTP clients in place of static bearer tokens. Expiry and revocation come first. ([#6](https://github.com/MiladMohammadi-AI/mcp-shield/issues/6))
- Tamper-evident audit storage or streaming to an external log system. ([#5](https://github.com/MiladMohammadi-AI/mcp-shield/issues/5))
- A pluggable semantic classifier alongside the pattern rules, measured on a new held-out set. ([#3](https://github.com/MiladMohammadi-AI/mcp-shield/issues/3))
- Per-client rate limits and budget rules, which address slow in-policy abuse. ([#4](https://github.com/MiladMohammadi-AI/mcp-shield/issues/4))
- An independent security review. ([#7](https://github.com/MiladMohammadi-AI/mcp-shield/issues/7))
