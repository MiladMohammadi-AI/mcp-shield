# Repository settings for discoverability

These settings have to be entered on GitHub by the maintainer. None of them guarantees a search position or traffic.

| Setting | Recommendation |
| --- | --- |
| Description | Experimental open-source security gateway for AI agents: inspects MCP tools, enforces least privilege, requires human approval and audits every tool call. |
| Website | The GitHub Pages address, once the documentation is published |
| Topics | `mcp` `model-context-protocol` `mcp-security` `ai-agents` `ai-security` `agent-security` `cybersecurity` `prompt-injection` `tool-poisoning` `access-control` `security-gateway` `human-in-the-loop` `llm-security` `python` `fastapi` `docker` `devsecops` |
| Social preview | Upload `assets/marketing/social-preview.png` under Settings, General |
| About section | Show releases, hide packages and deployments while they are empty |
| Security | Enable private vulnerability reporting, since SECURITY.md links to it. Enable Dependabot alerts and secret scanning |
| Branch protection | Require the CI jobs for `main` |

## Pages that answer search questions

| Question | Page |
| --- | --- |
| How do I secure MCP tools? | [guides/secure-mcp-tools.md](guides/secure-mcp-tools.md) |
| How do I enforce least privilege for AI agents? | [guides/least-privilege.md](guides/least-privilege.md) |
| How do I require human approval? | [guides/human-approval.md](guides/human-approval.md) |
| How do I detect MCP tool poisoning? | [guides/inspect-tool-metadata.md](guides/inspect-tool-metadata.md) |
| How do I audit agent tool calls? | [guides/audit-tool-execution.md](guides/audit-tool-execution.md) |
| How do I evaluate an MCP security gateway? | [guides/evaluate-a-gateway.md](guides/evaluate-a-gateway.md) |
