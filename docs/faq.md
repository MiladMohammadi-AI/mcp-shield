# FAQ

**Is this an AI agent firewall?**
No. It decides which tool calls pass, but it does not filter prompts, model output or tool results, and it is not a certified security product.

**Does it need an API key or a language model?**
No. All checks run locally.

**Does my agent need changes?**
Only its MCP server entry. It should handle `approval_required` by telling the user and repeating the identical call later.

**Can it detect every prompt injection?**
No. It looks for known patterns in tool metadata and misses many new ones. That is why policy and approval do not depend on detection.

**What happens if the gateway stops?**
Agents lose access to the tools behind it. Nothing falls back to a direct connection.

**A harmless tool is blocked. What now?**
Read the finding in **Threat detection**. If the tool is fine, accept it in **Tool inventory**. Please also report the false alarm.

**Why was my approved call held again?**
The arguments differ, the approval expired, it was already used, or the tool changed.

**Can I approve everything from one agent for an hour?**
No, on purpose. If a call is routine, allow it in the policy with limits.

**Can several people review?**
Yes. Give each person an own entry under `console`, so the audit log shows who decided.

**Is it ready for production?**
It is experimental, without an independent audit or known production use. Read the [limitations](limitations.md) and test it with your own servers first.
