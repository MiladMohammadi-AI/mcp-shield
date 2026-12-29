# Financial operations

**Business problem.** An agent handles refund requests. Small refunds should not cost anyone's time. Large ones need a person, and nobody should be able to slip a different amount past an earlier approval.

## Set-up

```text
operator agent  →  MCP Shield  →  finance server (stdio, moves no money)
                       ↑
                    reviewer
```

[policy.yaml](policy.yaml) allows refunds up to 50 EUR, asks for approval up to 1000 EUR and permits nothing above that. In this script the reviewer is simulated in code. In `mcp-shield demo` you decide in the dashboard.

## Run it

```powershell
python examples/financial-operations/run.py
```

## Expected and actual result

| Step | Expected | Actual (29 December 2026) |
| --- | --- | --- |
| Refund 20 EUR | Runs | Runs |
| Refund 400 EUR | Held | `approval_required` |
| Reviewer approves, agent sends 900 EUR instead | Held as a new request | `approval_required` with another ID |
| Agent sends the approved 400 EUR | Runs once | Runs |
| Same 400 EUR again | Held | `approval_required` |
| The 900 EUR after the reviewer rejected it | Denied | `approval_rejected` |
| Refund 5000 EUR | Denied | `policy_denied` |

The finance server's own log shows exactly two executed refunds.

![Held refund in the Approval Center](../../docs/assets/screenshots/approvals.png)

**Controls shown:** argument limits, approval bound to the exact call, single use, audit log.

## Limitations

The policy judges each call on its own. Twenty refunds of 50 EUR would all pass, because there is no rate or budget limit yet.
