# Security policy

MCP Shield is experimental. It is not a certified security product and should not be the only protection of a system.

## Report a vulnerability

Please report it privately through [GitHub security advisories](https://github.com/MiladMohammadi-AI/mcp-shield/security/advisories/new), not in a public issue. Include the version, a configuration without secrets, and the steps to reproduce the problem. This is a small project maintained in spare time, so there is no guaranteed response time.

## Supported versions

Only the latest release receives fixes.

## What counts as a vulnerability

- A call runs although the policy, inspection or a missing approval should have stopped it
- An approval works twice, for other arguments, for another client or after it expired
- An agent token can use the console, or a console role can do more than documented
- A secret in a documented format reaches the database or an export
- Hostile tool metadata or arguments run code in the gateway or the dashboard

A malicious description that inspection does not recognize is a known limitation, not a vulnerability. Please open a [detection gap issue](https://github.com/MiladMohammadi-AI/mcp-shield/issues/new?template=detection_gap.yml) for it.

## Known security limitations

| Limitation | What you can do today |
| --- | --- |
| Tool results are not inspected and can contain prompt injection | Connect only servers whose content you trust, and require approval for actions that follow from it |
| Inspection missed 35 of 60 unseen poisoned tools | Set `trust.on_first_use: false`, so that a person accepts every tool, and permit tools by name |
| No limits across several calls | Set tight limits per call and watch the audit log |
| The audit log can be changed by anyone with write access to the database | Restrict access to the file and export events to a separate system |
| Tokens do not expire and cannot be revoked while the gateway runs | Change the environment variable and restart. Use one token per agent and person |
| No independent audit | Test it with your own servers before you rely on it |

The [threat model](docs/threat-model.md) and [limitations](docs/limitations.md) have more detail.

## Dependencies

Checked on 29 December 2026: `pip-audit` and `npm audit` report no known vulnerability. CI repeats both for each pull request.
