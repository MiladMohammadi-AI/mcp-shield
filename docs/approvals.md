# Approval workflows

A rule with `effect: require_approval`, or a tool of class `sensitive`, holds the call until a person decides.

![Approval workflow](assets/diagrams/approval-workflow.png)

## What an approval covers

The gateway computes a SHA-256 fingerprint over the client, its role, the tool, the tool's full definition and the exact arguments. If any of them changes, the approval does not fit. Numbers are compared by value, so `400` and `400.0` are the same.

| Property | How it is enforced |
| --- | --- |
| Works once | One conditional database update marks it as used. Of many parallel retries, one succeeds |
| Expires | Requests and unused approvals end after `approval.ttl_seconds` |
| Cannot be self-granted | Agents and people use different tokens, and an agent token is not accepted by the console |
| A rejection stands | The same call stays rejected for one lifetime, so an agent cannot wear a reviewer down |
| No flooding | `approval.max_pending_per_client` limits open requests |
| Policy still applies | The policy is evaluated again when the approved call arrives |

## States

```text
pending → approved → used
pending → rejected
pending or approved → expired
```

## Review a request

The Approval Center shows the client, the exact arguments, the rule that asked for approval, findings about the tool and the remaining time. Known secret formats appear as `[REDACTED]`. If a hidden value matters for your decision, reject the request and ask the owner of the agent.

## Approve through the API

```text
POST /api/approvals/{id}/approve
Authorization: Bearer <console token with reviewer access>
Content-Type: application/json

{"note": "Outage confirmed in ticket 4711"}
```

## Keep the call open instead of retrying

Some agents do not repeat a call well. Set `approval.wait_seconds: 60` to keep the first call open. After the wait, tool definition and policy are checked again before anything runs. The client's own timeout must be longer.
