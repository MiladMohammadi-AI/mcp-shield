# How to require human approval for sensitive operations

Human-in-the-loop approval helps only if people see few requests and the approved action is exactly the one that runs.

**Choose the operations.** Good candidates cannot be undone, cost money, leave the organization or change permissions. Do not ask for routine reads: people who approve everything stop reading.

**Split by amount or target.** Let small cases run and hold the rest:

```yaml
- id: small-refund
  effect: allow
  tools: ["finance/issue_refund"]
  arguments: { amount: { min: 0.01, max: 50 } }
- id: large-refund
  effect: require_approval
  tools: ["finance/issue_refund"]
  arguments: { amount: { min: 0.01, max: 1000 } }
  reason: Refunds above 50 EUR need a human decision.
```

The `reason` is shown to the reviewer.

**Name the reviewers.** Each person gets an own console entry with `access: reviewer`, so the log shows who decided.

**Tell the agent what to do.** Add a sentence to its instructions, for example: *If a tool answers `approval_required`, tell the user and send the identical call again after approval.*

**Test the unhappy paths.** Change an argument after approval, use an approval twice, and let one expire. All three must fail. The [financial example](https://github.com/MiladMohammadi-AI/mcp-shield/tree/main/examples/financial-operations) shows the first two.

How approvals are bound and used up is described under [approval workflows](../approvals.md).
