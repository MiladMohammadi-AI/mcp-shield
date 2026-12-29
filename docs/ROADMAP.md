# Roadmap

Each phase runs the same loop: plan, implement, execute, test, review, fix, document, verify.
Status lives in [PROGRESS.md](PROGRESS.md); the pass/fail definition lives in [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md).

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

- Tool *result* inspection. Today only metadata and arguments are inspected.
- Proxying MCP resources and prompts under policy. Today they are not exposed at all.
- OAuth 2.1 token verification for HTTP clients in place of static bearer tokens.
- Tamper-evident audit storage or streaming to an external log system.
- A pluggable semantic classifier alongside the pattern rules.
- Per-client rate limits and budget rules, which address slow in-policy abuse.
