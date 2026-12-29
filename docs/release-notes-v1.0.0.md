# Release notes: v1.0.0 (draft)

*Not released. Publish after the maintainer's approval and a green CI run, including the container job.*

MCP Shield is a security gateway between AI agents and MCP servers. This is the first release.

## Highlights

- **Works with existing MCP clients** over stdio and Streamable HTTP, without changes to the agent
- **Tool inspection** with 24 explainable rules, and blocking of tools that change after they were trusted
- **Least-privilege policy** in YAML with roles and limits on argument values
- **Human approval** that covers one exact call and works once
- **Audit log and dashboard** with search, export and a playground
- **Reproducible benchmark** on held-out data, including everything it missed

## Install

```powershell
git clone --branch v1.0.0 https://github.com/MiladMohammadi-AI/mcp-shield.git
cd mcp-shield
python -m venv .venv
.venv\Scripts\activate
pip install -e . -c constraints.txt
npm --prefix frontend ci
npm --prefix frontend run build
mcp-shield demo
```

## Measured

With all layers, 57 of 100 unsafe held-out calls were stopped and 98 of 100 legitimate calls were handled correctly. Without the gateway, 8 unsafe calls were stopped. All data is synthetic.

## Known limitations

- Inspection blocked 42% of unseen malicious tools. Do not rely on detection alone.
- Tool results are not inspected. MCP resources and prompts are not forwarded.
- The audit log is not tamper-proof, tokens are static, and there is no rate limit.

See the [limitations](limitations.md) for the full list.
