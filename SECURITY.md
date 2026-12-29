# Security policy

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

## Known dependency advisory

Checked on 29 December 2026: `pip-audit` reports CVE-2026-137940 for Pillow 13.0.0, and no fixed version exists yet. The flaw needs integer math on a crafted TIFF image. Pillow is only installed with the optional `charts` extra, draws charts from the project's own results, and never runs in the gateway. The CI audit covers the runtime and development dependencies, which have no known vulnerability.
