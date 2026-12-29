# Examples

Each example is one command. It starts real MCP servers as local processes, connects the official MCP SDK client through the gateway, prints every decision and checks its own claims. The exit code is 1 if a claim does not hold. All data is synthetic, nothing leaves your machine, and every run starts with an empty temporary database.

| Example | Command |
| --- | --- |
| [Enterprise assistant](enterprise-assistant/README.md) | `python examples/enterprise-assistant/run.py` |
| [Financial operations](financial-operations/README.md) | `python examples/financial-operations/run.py` |
| [Untrusted MCP server](untrusted-mcp-server/README.md) | `python examples/untrusted-mcp-server/run.py` |

Install the project first with `pip install -e . -c constraints.txt`. The shared set-up code is in [common.py](common.py). Checks such as "the server never received that call" read a log written by the server itself, not by the gateway.
