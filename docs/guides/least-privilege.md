# How to enforce least privilege for AI agents

Least privilege means that an agent can do what its task needs and nothing else. A system prompt cannot guarantee that, because the model may be talked out of it. A policy outside the model can.

**Start from the task.** Write down which tools and which argument values the task needs. Give each agent its own client entry and role:

```yaml
clients:
  - { id: support-agent, role: support, token_env: SUPPORT_TOKEN }
```

**Allow only those tools.** Everything else is denied without a rule:

```yaml
roles:
  support:
    operations: [read_only, write]
    rules:
      - id: read-tickets
        effect: allow
        tools: ["helpdesk/get_ticket", "helpdesk/search_tickets"]
      - id: internal-reply
        effect: allow
        tools: ["helpdesk/reply"]
        arguments:
          recipient: { pattern: "[a-z.]+@example\\.com" }
          text: { max_length: 4000 }
```

**Use the operation class as a ceiling.** A role with `operations: [read_only]` cannot write, even if someone adds a wrong rule later.

**Check it before you use it.** The dashboard's permission matrix shows which role can use which tool. *Test a call* explains why a call passes or fails. Try the values that should fail, too.

**Tighten it over time.** Filter the audit log by client. A tool that was never used in weeks can probably go.

A complete example: [enterprise-assistant](https://github.com/MiladMohammadi-AI/mcp-shield/tree/main/examples/enterprise-assistant).
