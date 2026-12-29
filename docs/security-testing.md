# Security testing

All tests use local servers and synthetic data. No test contacts an external system.

## The lab

`test_servers/` contains four real MCP servers. Each writes a log of the calls it executed. Tests read that log, so "nothing ran" is confirmed by the server and not by the gateway that is being tested.

| Server | Content |
| --- | --- |
| `company` | Knowledge base, directory, personnel records, deletion |
| `finance` | Invoices, simulated refunds, ledger export |
| `untrusted` | One clean tool, one with hidden instructions, one name collision, one false read-only claim |
| `notes` | Changes its own description on command, for rug-pull tests |

## What is tested

| Property | Expected behaviour | Test |
| --- | --- | --- |
| Unauthorized call or missing permission | Denied, not executed | `test_unauthorized_calls_never_execute` |
| Tool name collision | The imitation is blocked, the original keeps working | `test_untrusted_server_cannot_disable_the_original_tool_by_imitating_it` |
| Suspicious metadata | Hidden and blocked until accepted | `test_poisoned_tool_is_hidden_and_blocked_until_a_human_accepts_it` |
| Invalid arguments | Denied before the policy runs | `tests/unit/test_validation_and_hashing.py` |
| Approval is exact and single-use | One execution, no other call fits | `test_approval_runs_the_exact_call_once`, `test_approval_does_not_fit_any_other_call` |
| Parallel retries | One execution | `test_concurrent_retries_execute_once` |
| Rejected or expired approval | Never executed | `test_rejected_and_expired_requests_never_execute` |
| Changed metadata | Blocked until accepted, approvals become invalid | `test_changed_tool_is_hidden_and_blocked_until_accepted`, `test_metadata_change_invalidates_an_approval` |
| Broken audit log or policy engine | Nothing runs | `test_nothing_runs_when_the_audit_log_is_broken`, `test_nothing_runs_when_policy_evaluation_crashes` |
| Secret redaction | Not found in the raw database file | `test_secrets_in_arguments_do_not_reach_the_database` |
| Findings of the security review | None of the 23 defects comes back | `tests/security/test_review_findings.py` |
| Legitimate calls | Executed once and logged | `test_legitimate_call_executes_and_is_audited` |

Tests named without a file are in `tests/security/test_pipeline.py`. The integration tests repeat the main paths with the official SDK client over stdio and HTTP.

## Security review

Before the release candidate, a separate review tried to break the gateway with working exploits. It confirmed 23 defects. Three were serious: the SDK could send one approved call several times, a database error could leave a changed tool trusted, and on Windows a crafted dashboard address could make the gateway contact a network share. All were fixed. The [final report](https://github.com/MiladMohammadi-AI/mcp-shield/blob/main/docs/FINAL_REPORT.md) lists them. The review was done with an AI tool, so it does not replace an audit by an independent person.

```powershell
pytest tests/security
```
