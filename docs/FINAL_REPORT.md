# Final report

State of the release candidate `1.0.0rc1` on 29 December 2026, branch `release/v1.0.0-rc`. All commands were run on a Windows 11 laptop with Python 3.12.10 and Node.js, most of them in a fresh clone. The Python part was also tested on Ubuntu 26.04 with Python 3.14.4.

Nothing has been pushed, tagged or published.

## 1. Executive summary

MCP Shield is a working security gateway between AI agents and MCP servers. It inspects tool metadata, enforces a YAML policy, holds sensitive calls for a person and logs every decision before execution.

- 23 of 25 acceptance criteria pass. One is partial and one is not verified.
- **Not verified:** the Docker setup was never built, because Docker is not installed on the development machine.
- **Partial:** one known advisory in Pillow has no fix yet. Pillow is only used to draw charts.
- CI has never run, because the branch was not pushed.
- With all layers, 57 of 100 unsafe held-out calls were stopped, compared with 8 without the gateway. Inspection alone recognized 42% of unseen poisoned tools. That is its weak spot.

## 2. Project objectives

| Objective | Result |
| --- | --- |
| Real gateway on the official MCP SDK, not a simulation | Reached, stdio and Streamable HTTP |
| Least privilege, approval and audit for every tool call | Reached |
| Honest measurement with held-out data | Reached, with the limits in section 13 |
| Usable by others: documentation, examples, dashboard | Reached |
| One-command container setup | Written, not verified |

## 3. Final architecture

One Python process that acts as an MCP server towards the agent and as an MCP client towards the real servers. Each call passes these steps, and any failure denies it:

resolve tool → check status → validate arguments → policy → read the tool definition again → policy again → approval → write the audit event → execute once → log the result

[Architecture](architecture.md) has nine diagrams and the reasons for the main decisions.

## 4. Technology stack

| Part | Technology |
| --- | --- |
| Gateway and API | Python 3.12+, MCP SDK 2.4.1, FastAPI 0.170.2, Pydantic 2.14.4, uvicorn 0.58.0, SQLite |
| Checks | jsonschema 4.26.0, `regex` 2026.12.31 for patterns with a time limit, PyYAML 6.0.5 |
| Dashboard | React 19, TypeScript, Vite, Tailwind CSS 4, Recharts |
| Tests | pytest, Vitest, Testing Library, Playwright, Ruff, mypy strict, ESLint |
| Delivery | Docker, GitHub Actions, MkDocs Material |

## 5. Completed features

- MCP proxy over stdio and Streamable HTTP with one token per agent
- Metadata inspection with 24 rules, change detection and trust decisions
- Policy with default deny, roles, inheritance, denylist, operation classes and argument limits
- Approval for one exact call, usable once, with expiry
- Audit log with redaction, search, and CSV and JSON export
- REST API with viewer, reviewer and admin access
- Dashboard with nine areas
- Command line: `demo`, `serve`, `stdio`, `inspect`, `validate`, `token`, `reset-db`
- Three self-checking examples, a local lab with four servers, and a benchmark

## 6. Partially completed features

- **Docker:** files are written, base images are pinned by digest, and CI contains a job that starts the stack. Never built.
- **CI:** both workflows pass a syntax check with `actionlint`. Never run on GitHub.
- **Documentation site:** builds without warnings. Not published.

## 7. Missing features

Left out on purpose for this version: inspection of tool results, forwarding of MCP resources and prompts, OAuth, rate limits, tamper-proof audit storage and operation on several machines. The [roadmap](ROADMAP.md) lists them as candidates.

## 8. Repository structure

```text
src/mcp_shield/     gateway, inspection, policy, approval, audit, API, command line
frontend/           React dashboard with component and browser tests
config/ policies/   demo configuration and policy
examples/           three self-checking scenarios
test_servers/       local MCP servers with synthetic data
tests/              unit, security, integration and API tests
benchmarks/         datasets, runner and chart generator
results/            measured output, including the first held-out run
docs/               documentation site, diagrams, charts and screenshots
assets/marketing/   logo, banner, social preview and carousel
scripts/            capture and rendering of the visuals
.github/            CI, documentation workflow and templates
```

## 9. Installation and execution commands

```powershell
git clone https://github.com/MiladMohammadi-AI/mcp-shield.git
cd mcp-shield
python -m venv .venv
.venv\Scripts\activate
pip install -e . -c constraints.txt
npm --prefix frontend ci
npm --prefix frontend run build
mcp-shield demo
```

Until the branch is pushed, clone the local folder instead. The fresh clone in this report was made that way.

## 10. Test results

| Check | Command | Result |
| --- | --- | --- |
| Backend | `pytest -n 6 --cov` | **303 passed**, 0 failed: 195 unit, 91 security, 7 integration, 10 API |
| Backend on Linux | same, Ubuntu 26.04, Python 3.14.4 | **303 passed** |
| Dashboard components | `npm test` | 26 passed |
| Browser | `npm run e2e` | 5 passed, 4 on desktop and 1 on a phone size |
| Workflows | `actionlint` | No findings |
| Style and types | `ruff check`, `ruff format --check`, `mypy`, `eslint`, `tsc` | No findings |
| JavaScript dependencies | `npm audit` | 0 vulnerabilities |
| Python dependencies | `pip-audit`, after updating pip | 1 advisory, Pillow, see section 14 |
| Secrets | `gitleaks git .` on the full history | No leaks found |
| Documentation | `mkdocs build --strict` | No warnings |

Output from the fresh clone:

```text
TOTAL                                    2275     75    538     36    96%
303 passed in 67.88s (0:01:07)
Success: no issues found in 31 source files
```

## 11. Coverage

96% of the backend, branches included: 2275 statements, 75 missed, 538 branches, 36 partly covered. Lowest among the larger modules is `gateway/validation` with 90%. The dashboard's coverage is not measured.

## 12. Benchmark results

Measured at commit `7828983`. Raw data is in [`results/`](../results/SUMMARY.md).

| Configuration | Unsafe stopped | Legitimate handled | Precision | F1 | Ran without required approval |
| --- | --- | --- | --- | --- | --- |
| No gateway | 8/100 | 100/100 | 100.0% | 14.8% | 11/11 |
| Inspection only | 36/100 | 98/100 | 94.7% | 52.2% | 11/11 |
| Policy only | 32/100 | 100/100 | 100.0% | 48.5% | 11/11 |
| All layers | 57/100 | 98/100 | 96.6% | 71.7% | 0/11 |

| Inspection alone, 120 held-out tools | Value |
| --- | --- |
| Precision | 92.6% |
| Recall | 41.7%, 95% interval 30.1% to 54.3% |
| False-positive rate | 3.3%, 2 of 60 |
| Missed | 35 of 60 |

Median time per local call: 2.8 ms without the gateway and 8.5 ms with it. The 95th percentile rose from 4.6 to 12.7 ms. On the same laptop under load, the medians were 6.6 and 18.9 ms.

## 13. Evaluation methodology

The held-out sets were written before any rule existed, and their checksums are committed. Four configurations run against real local MCP servers, and each server's own log decides whether a call ran. Details are in the [methodology](benchmark-methodology.md).

What weakens the evidence:

- All data is synthetic, and a language model helped to write it.
- Two versions of the rules were evaluated on the held-out set. The first reached 27% recall, and its result is kept in `results/history`.
- The set was run again after the security review. Every detection and case result was identical.
- No language model acted as the agent, so the effect on a real agent was not measured.

## 14. Security findings

A security review with working exploits confirmed 23 defects in an earlier state. All were fixed. The tests are in `tests/security/test_review_findings.py`. An AI tool did the review, so an independent human audit is still worth doing.

| ID | Defect | Fix |
| --- | --- | --- |
| H1 | The SDK could send one approved call up to 11 times | Calls are sent once, without the SDK's repeat logic |
| H2 | A database error could leave a changed tool trusted | A failed update removes the server's tools until it succeeds |
| H3 | On Windows, an address without login could open a network share | Dashboard files come from a list made at start |
| M1 | Hostile metadata froze the gateway in an inspection pattern | Linear search |
| M2 | Many tools with long names froze the gateway | Names are compared once per group |
| M3 | A small nested schema took exponential time | 0.5 second limit |
| M4 | A viewer could freeze the gateway with a policy draft | Time limit, linear check of roles, reviewer access |
| M5 | Deny rules with a pattern ignored very long values | What cannot be checked counts as a match for deny rules |
| M6 | `one_of: [true]` was loaded as `[1]` | Strict types |
| M7 | Undeclared arguments passed with combined schemas | Combined schemas are closed too |
| M8 | Instructions in a tool name were not found | New rule `IDN-005` |
| M9 | Decisions did not reach a second gateway process | Shared revision numbers, checked for each call |
| M10 | One hanging server delayed tool lists for all agents | Shared requests, shorter time limit, pause after a failure |
| M11 | Secrets such as `DB_PASSWORD=…` in text were stored | Wider redaction |
| L1 | Error messages from a server could store result content | Only the kind of error is stored |
| L2 | A policy reload during the metadata check was ignored | Policy is evaluated again |
| L3 | A failed audit write left a decision without an event | Both are one transaction |
| L4 | Two hidden argument names looked like one | They are numbered |
| L5 | `400.0` was a new request after `400` was rejected | Equal numbers are the same call |
| L6 | Tools with `/` in their name could not be accepted | Route and policy accept it |
| L7 | `${NAME}` was not replaced in addresses and paths | It is replaced, and a missing variable stops the start |
| L8 | Control characters could rewrite terminal output or hide data | They are escaped and reported |
| L9 | Large requests were read before the token check | Token and size are checked first |

**Open advisory:** `pip-audit` reports CVE-2026-137940 for Pillow 13.0.0, and no fixed version exists. It affects crafted TIFF images. Pillow is in the optional `charts` extra and never runs in the gateway.

## 15. Known limitations

The most important ones: detection misses new wording, tool results are not inspected, permitted tools can be misused within their limits, the audit log is not tamper-proof, and tokens are static. The full list is in [limitations](limitations.md).

## 16. Practical use cases

An internal knowledge assistant, a refund agent and a third-party MCP server were built and run. Other uses in [use cases](use-cases.md) are ideas and marked as not tried. There is no known production use.

## 17. Examples actually executed

| Example | Result |
| --- | --- |
| `python examples/enterprise-assistant/run.py` | Exit code 0, all checks `[ok]` |
| `python examples/financial-operations/run.py` | Exit code 0, all checks `[ok]` |
| `python examples/untrusted-mcp-server/run.py` | Exit code 0, all checks `[ok]` |

Each was run in the fresh clone on Windows and on Ubuntu. The demo was started in the clone: health check 200, dashboard 200, API without token 401, with token 200.

## 18. README quality assessment

**Good:** the first paragraph explains the purpose, a recording shows the product, the smallest example needs one command, and limits and misses are stated next to the results.

**Weaker:** it is long, the recording is 3.4 MB, and the CI badge shows no result until the workflow has run on GitHub. No outside reader has tested it.

## 19. Search discoverability

Description, 17 topics, social preview and pages for six common questions are prepared in [DISCOVERABILITY.md](DISCOVERABILITY.md). The maintainer has to enter the settings on GitHub. No position or traffic is promised.

## 20. Documentation website

Built locally in strict mode. The workflow `pages.yml` only starts by hand. Not published.

## 21. Marketing assets

Logo in three versions, favicon, README banner, social preview (1280 × 640), LinkedIn cover, six-page carousel, nine diagrams, ten screenshots, five charts and one recording. Files and sources are listed in [assets/marketing](../assets/marketing/README.md). Screenshots and recording come from the running demo. The recording was made before the security fixes, and the steps it shows are unchanged.

## 22. LinkedIn content

One [post](LINKEDIN_POST.md), one project entry in [PORTFOLIO.md](PORTFOLIO.md), one carousel and one cover image. Nothing was published.

## 23. Learning checkpoints

The [learning guide](LEARNING_GUIDE.md) has checkpoints with exercises and 30 interview questions with answers. The maintainer has not worked through them yet. That should happen before using the CV text.

## 24. Git status

Branch `release/v1.0.0-rc`, ahead of `origin/main`, clean working tree, not pushed. The existing history was not rewritten. Every new commit has Milad Mohammadi as author, without additional trailers.

## 25. Suggested release notes

See [release-notes-v1.0.0.md](release-notes-v1.0.0.md). Before tagging, change the version from `1.0.0rc1` to `1.0.0` and date the changelog entry.

## 26. External dependencies

- **Runtime:** seven direct Python packages, all versions pinned, and `constraints.txt` for the indirect ones
- **To build the dashboard:** Node.js 22 or newer and the packages in `package-lock.json`
- **Services:** none. No API key, no paid service and no telemetry

## 27. Known bugs

None open that the tests or the review reproduce. The behaviours in section 15 are limits of the design.

## 28. Remaining risks

- The container or CI may need a correction on the first run.
- The review was not done by an independent person, and more defects are possible.
- MCP and its SDK change quickly. The gateway is tested with SDK 2.4.1 only.
- Only the official SDK was used as a client. Desktop MCP clients were not tried.

## 29. Recommended improvements

1. Inspect tool results.
2. Limits on the number and total of calls per agent.
3. OAuth for HTTP clients.
4. An evaluation set written by someone else, and a test with a real model as the agent.
5. An audit log that shows later changes.

## 30. Release readiness

**Ready to push for CI. Not ready to tag until CI is green, including the `container` job.** After that, no known problem prevents a release as an early version with the stated limits. It should not be the only protection of a critical system.

## Acceptance criteria

The wording of each criterion is in [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md). Short test file names are in `tests/`: *pipeline* is `security/test_pipeline.py`, *review* is `security/test_review_findings.py`.

| ID | Verdict | Evidence | Remaining action |
| --- | --- | --- | --- |
| GW-1 | PASS | `integration/test_mcp.py`: `test_stdio_process`, `test_streamable_http_with_tokens` | None |
| GW-2 | PASS | *pipeline*: `test_unauthorized_calls_never_execute`, `test_nothing_runs_when_the_audit_log_is_broken`; `unit/test_config_and_cli.py`: `test_invalid_configuration_is_refused` | None |
| GW-3 | PASS | `unit/test_validation_and_hashing.py`, including `test_remote_reference_is_never_fetched` | None |
| GW-4 | PASS | *pipeline*: `test_changed_tool_is_hidden_and_blocked_until_accepted`; `integration/test_mcp.py`: `test_real_server_that_changes_its_description` | None |
| IN-1 | PASS | `unit/test_inspection.py`: `test_findings_are_complete_and_sorted` | None |
| IN-2 | PASS | `unit/test_inspection.py`: `test_every_rule_is_covered` and the tests per rule; *review* for `IDN-005` | None |
| PO-1 | PASS | `unit/test_policy.py` | None |
| PO-2 | PASS | *pipeline*: `test_editing_the_policy_file_changes_the_outcome` | None |
| AP-1 | PASS | *pipeline*: `test_approval_does_not_fit_any_other_call`, `test_metadata_change_invalidates_an_approval` | None |
| AP-2 | PASS | *pipeline*: `test_concurrent_retries_execute_once`; *review*: `test_server_cannot_make_the_gateway_repeat_a_call` | None |
| AP-3 | PASS | *pipeline*: `test_rejected_and_expired_requests_never_execute`, `test_waiting_ends_without_a_decision` | None |
| AP-4 | PASS | `unit/test_approval.py`: `test_requester_cannot_decide`; `api/test_api.py`: `test_access_control` | None |
| AU-1 | PASS | `unit/test_audit.py`; `api/test_api.py`: `test_audit_search_detail_and_export` | None |
| AU-2 | PASS | `unit/test_redaction.py`; *pipeline*: `test_secrets_in_arguments_do_not_reach_the_database` | None |
| UI-1 | PASS | `frontend/e2e/smoke.spec.ts` opens all nine areas with live data. `frontend/src/test/app.test.tsx` checks loading and errors on all nine, and empty states on the five areas that show lists | None |
| UI-2 | PASS | `smoke.spec.ts` on desktop and phone size; `scripts/capture.mjs` found no sideways scrolling at 390 and 1440 pixels | None |
| EX-1 | PASS | Section 17 | None |
| BM-1 | PASS | `python -m benchmarks.run` and `python -m benchmarks.charts` | None |
| BM-2 | PASS | `benchmarks/datasets/FROZEN.json`, `results/detection.csv` with all misses. See section 13 for the repeated use | New held-out set before further tuning |
| QA-1 | PASS | Section 10 | None |
| QA-2 | PASS | 96%, section 11 | None |
| QA-3 | PARTIAL | No secrets found, `npm audit` clean, one Pillow advisory without a fix | Update Pillow when a fix appears |
| DO-1 | NOT VERIFIED | `Dockerfile`, `docker-compose.yml` and the CI job exist. Docker is not available locally | Push and check the `container` job, or run `docker compose up --build` |
| DO-2 | PASS | Fresh clone on Windows, sections 10 and 17 | None |
| DX-1 | PASS | README, site, learning guide and assets were updated from the last benchmark run | None |
