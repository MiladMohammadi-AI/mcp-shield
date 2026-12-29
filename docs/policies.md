# Security policies

A policy answers one question: may this role call this tool with these arguments? The answer is `allow`, `deny` or `require_approval`. Whatever no rule permits is denied.

```yaml
version: 1
name: example
default: deny                     # the only accepted value

operations:                       # unlisted tools count as sensitive
  "company/get_*": read_only
  "finance/issue_refund": write
  "company/delete_document": sensitive

denylist:                         # nobody, whatever the role
  - "company/get_employee_record"

roles:
  analyst:
    operations: [read_only]
    rules:
      - id: read-company
        effect: allow
        tools: ["company/get_*"]
  operator:
    inherits: [analyst]
    operations: [read_only, write]
    rules:
      - id: small-refund
        effect: allow
        tools: ["finance/issue_refund"]
        arguments:
          invoice_id: { pattern: "INV-[0-9]{4}" }
          amount: { min: 0.01, max: 50 }
      - id: large-refund
        effect: require_approval
        tools: ["finance/issue_refund"]
        arguments:
          amount: { min: 0.01, max: 1000 }
        reason: Refunds above 50 EUR need a human decision.
```

## Evaluation order

1. **Denylist.** A match denies.
2. **Operation class.** The role must be allowed to use the class of the tool. This also caps inherited rules.
3. **Deny rules.** Any matching rule with `effect: deny` wins, wherever it stands.
4. **First matching rule**, own rules before inherited ones.
5. **Nothing matched:** denied.

A `sensitive` tool always needs approval, even if a rule says `allow`.

## Tool patterns

`server/tool`, with `*` as a wildcard in either part, or a single `*` for everything.

## Argument conditions

| Condition | Meaning |
| --- | --- |
| `equals`, `one_of` | Exact value, or one of a list |
| `pattern` | Regular expression that must match the whole text, up to 1000 characters long |
| `min`, `max` | Numeric limits |
| `max_length` | Longest text |
| `optional: true` | The rule still matches if the argument is missing |

All conditions of a rule must hold. If a condition cannot be checked, for example because a number arrives as text or a pattern takes too long, a permitting rule does not match and a deny rule does. Neither fails open. A missing argument without `optional: true` means that the rule does not match, so list it as optional in a deny rule that should hold without it.

 Conditions apply to top-level arguments. An argument the tool's schema does not declare is rejected before the policy runs, unless the schema states that it accepts extra ones.

## Test and activate a change

```powershell
mcp-shield validate -c config.yaml
```

The **Policy** page of the dashboard checks a draft and evaluates single calls without executing them. To activate a change, edit the file, then restart the gateway or press **Reload from disk** as an admin. An invalid file is refused and the running policy stays in force. Approved calls that were not used yet are checked against the new policy.

![Policy page](assets/screenshots/policy.png)
