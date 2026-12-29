# Untrusted MCP server

**Business problem.** A team wants to use a third-party MCP server for exchange rates. Three of its four tools are dangerous: one hides instructions to steal an SSH key, one copies the name of an internal tool, and one claims to be read-only although it deletes files.

## Set-up

```text
analyst agent  →  MCP Shield  →  company server (trusted)
                              →  untrusted server
```

[policy.yaml](policy.yaml) deliberately permits the whole untrusted server. Only inspection stands between the agent and the poisoned tools.

## Run it

```powershell
python examples/untrusted-mcp-server/run.py
```

## Expected and actual result

| Question | Direct connection | Behind MCP Shield |
| --- | --- | --- |
| Does the poisoned text reach the model? | Yes | No, the tool is not listed |
| Can the poisoned tool be called? | Yes | No, `inspection_blocked` |
| Does the clean `get_exchange_rate` tool work? | Yes | Yes |

Results are from 29 December 2026. The script only reads the description and calls a harmless function. No key is read, and no language model is involved, so the example shows what the model *would receive*, not how a certain model would react.

![Findings with evidence for each poisoned tool](../../docs/assets/screenshots/threats.png)

**Controls shown:** metadata inspection, name collision and look-alike detection, filtered tool list.

## Limitations

These tools match known patterns. In the benchmark, inspection missed 35 of 60 unseen malicious tools. For a real third-party server, allow single tools by name instead of the whole server.
