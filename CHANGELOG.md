# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com), and versions follow [Semantic Versioning](https://semver.org).

## [1.0.0] - 2026-12-29

First public release. Experimental, without an independent security audit.

### Added

- MCP gateway over stdio and Streamable HTTP, built on the official Python SDK
- Inspection of tool metadata with 24 rules, and detection of changes after a tool was trusted
- YAML policy with default deny, roles, operation classes, denylist and argument limits
- Single-use human approval, bound to the exact call
- Audit log with redaction, search and export
- Dashboard with nine areas, and a REST API with viewer, reviewer and admin access
- Three self-checking examples and a local security lab
- Benchmark with a frozen held-out set, and charts generated from its output
- Docker setup, continuous integration and documentation site

### Fixed before release

- 23 defects confirmed by a security review, among them repeated sending of an approved call by the SDK, trust that survived a database error, and network access through crafted dashboard paths on Windows

### Known limitations

- Tool results, MCP resources and MCP prompts are not inspected. Resources and prompts are not forwarded.
- Pattern rules blocked 42% of unseen malicious tools in the benchmark.
- Limits apply to single calls, not to several calls together.
- The audit log is not tamper-proof.
- Access tokens do not expire.
- No independent security audit has taken place.

[1.0.0]: https://github.com/MiladMohammadi-AI/mcp-shield/releases/tag/v1.0.0
