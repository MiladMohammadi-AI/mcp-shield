# MCP Shield

**An experimental open-source security gateway for AI agents that use the Model Context Protocol (MCP).** It sits between an agent and its MCP servers, checks every tool and every call, and records what happened.

![System architecture](assets/diagrams/system-architecture.png)

- **Inspect.** Tool names, descriptions and schemas are scanned for hidden instructions, exfiltration and impersonation.
- **Enforce.** A YAML policy decides which role may call which tool with which argument values. Everything else is denied.
- **Ask.** Sensitive calls wait until a person approves that exact call.
- **Record.** Every decision is logged before anything runs.

## Where to start

| You want to | Read |
| --- | --- |
| Try it in a few minutes | [Getting started](getting-started.md) |
| Put it in front of your own servers | [MCP integration](mcp-integration.md) and [Configuration](configuration.md) |
| Write rules | [Security policies](policies.md) |
| Know what it can and cannot stop | [Threat model](threat-model.md) and [Limitations](limitations.md) |
| Judge the evidence | [Benchmark methodology](benchmark-methodology.md) and [Results](results.md) |

MCP Shield is experimental. It has been tested with synthetic data on local servers. It has no security certification, no independent audit and no known production use.
