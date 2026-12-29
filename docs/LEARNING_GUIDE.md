# Learning guide

For the maintainer: what to understand, where to look and what to try, so that you can explain and defend the project. Work through the checkpoints with the code open.

## The ideas

**What MCP is.** The Model Context Protocol lets an AI application use external tools in a standard way. A *server* offers tools with a name, a description and a JSON Schema for the arguments. A *client* inside the agent lists them (`tools/list`) and calls them (`tools/call`), over standard input and output or HTTP.

**Why MCP security matters.** The description goes into the model's context, so whoever writes it can influence the model. The protocol does not say who may call what, and tool definitions can change at any time.

**How the gateway works.** It is a server on one side and a client on the other. `ShieldGateway.call_tool` runs all checks in order and executes at most once.

**Why a policy engine is needed.** Detection asks "does this look like an attack?" and is sometimes wrong. A policy asks "is this permitted?" and needs no guess.

**How approval works.** A held call gets a fingerprint. A person approves that fingerprint. The agent sends the call again, and one conditional `UPDATE` changes `approved` to `consumed`. Only the request that changed the row may run.

**How findings arise.** Text is normalized first, so invisible characters and look-alike letters do not hide words. Then each rule returns evidence and a location. The highest severity decides whether the tool is blocked.

**How the metrics work.** Of 60 unseen malicious tools, 25 were blocked: recall = 25 / 60 = 41.7%. Of 27 blocked tools, 25 were malicious: precision = 25 / 27 = 92.6%. F1 = 2 × precision × recall / (precision + recall) = 57.5%. False-positive rate = 2 / 60 = 3.3%.

**What the limits are.** Tool results, sequences of permitted calls, and anything that goes around the gateway. See [limitations](limitations.md).

## Checkpoints

| Module | Read | Try | You understand it when you can say |
| --- | --- | --- | --- |
| Pipeline | `gateway/core.py`: `call_tool`, `_authorize`, `_execute` | Make `AuditLog.record` raise an error, then run `tests/security` | why the decision is logged before execution |
| Trust | `gateway/registry.py` | Change a description in `notes_server.py` while the demo runs | why the whole definition is hashed, not only the description |
| Inspection | `inspection/text.py`, two rules in `rules.py` | Write one sentence that INJ-003 misses, then extend the rule with tests | why this improves one case but not detection in general |
| Policy | `policy/engine.py` | Lower the limit in `policies/default.yaml` and evaluate a call | why deny rules win and why sensitive tools always need approval |
| Approval | `approval/service.py`: `consume`, `hashing.py` | Remove the `status` condition from the update and run the parallel test | how two processes are kept from using one approval |
| Audit | `audit/redaction.py` | Add a new token format with a test | which secrets redaction cannot find |
| MCP edge | `gateway/server.py`, `gateway/upstream.py` | Run `examples/untrusted-mcp-server/run.py` in a debugger | what the agent receives when a call is denied |
| Evaluation | `benchmarks/run.py`, `metrics.py` | Compute the F1 score by hand from `detection.csv` | why the held-out set may not be used again |

**Change these yourself first:** a policy rule, a redaction format, an inspection rule, and the wait time for approvals. They are small, tested and typical for a live interview.

## 30 interview questions

### Architecture

**1. Why a gateway and not a library in the agent?**
The agent may be manipulated, so checks inside it are weak. A gateway also works with any MCP client. The price is an extra hop, and calls that go around it are not protected.

**2. What happens between `tools/call` and execution?**
Look up the tool and its status, validate arguments, evaluate the policy, read the tool definition again, use up an approval if one is needed, write the decision, execute.

**3. Why is the policy evaluated before the tool definition is read again?**
A denied call should not cause a request to the server. The definition is checked late, so the gap to the execution stays small. The policy is then evaluated once more, in case it was reloaded during that check.

**4. Why is everything in one process?**
The check and the execution belong together. A separate service would need its own authentication and could fail between both steps.

**5. Why SQLite?**
No extra service, and atomic updates that also work across processes. For several machines you would need a database server such as PostgreSQL.

**6. How can a stdio agent and the dashboard work together?**
They run as two processes with the same configuration and share the database. Approvals are read from there.

**7. Why are tools renamed to `server__tool`?**
Two servers can offer the same name. The prefix makes clear which one is called. Server IDs may not contain a double underscore, so the split is unambiguous.

**8. Which part would you change first for a larger installation?**
Static tokens: OAuth with short-lived tokens. After that the database.

### Security

**9. What is tool poisoning?**
Instructions for the model hidden in tool metadata. It works without calling the tool, which is why blocked tools are also removed from the list.

**10. What is a rug pull, and how is it handled?**
A tool changes after it was trusted. The gateway pins a hash of the full definition, compares it before each execution and blocks a changed tool until a person accepts it.

**11. Is there still a gap between check and call?**
Yes, a short one. MCP has no way to call a certain version of a tool. The server could also change its behaviour without changing the definition, and that is invisible.

**12. How do you stop an agent from changing an approved call?**
The approval stores a hash of client, role, tool definition and arguments in a canonical form. Another amount gives another hash.

**13. How do you stop double execution?**
`UPDATE … WHERE status = 'approved'` changes the row for one request only. Executions are never retried, because the first attempt may have had an effect.

**14. What does fail closed mean here?**
Every unexpected error ends in a refusal. If the audit log cannot be written, the call does not run. This costs availability.

**15. How could someone still steal data?**
Through a permitted tool, for example inside a search query, through a tool result that manipulates the model, or through a tool that inspection missed.

**16. Why does the validator not load remote schema references?**
The schema comes from an untrusted server. Loading an address from it would let that server make the gateway send requests into the internal network.

**17. How is the dashboard protected against hostile tool text?**
React inserts it as text, not as HTML. A content security policy is set, and tokens are sent in a header, so other websites cannot use them. A test renders an image tag with a script and checks that it stays text.

**18. Is the audit log tamper-proof?**
No. Anyone with write access to the file can change it. Hash chaining and an external store would help.

**19. Why can the dashboard not change the policy?**
A stolen token would otherwise allow an attacker to rewrite the rules. The file can be protected and reviewed.

### Evaluation

**20. How did you keep test data separate?**
The held-out set was written before the rules by a separate language-model session that did not see any code. Its checksum was committed, and the benchmark stops if the file changes. Only totals were looked at.

**21. Why 95% on one set and 42% on the other?**
The rules were written with the first set and learned its wording. That is overfitting, also without machine learning. The training data shows the same: 45 of 50 on the tuned half, 14 of 50 on the other.

**22. You used the held-out set twice. Is that a problem?**
It is a weakness. The second version was tuned only on other data, but the decision to improve came from the first result. Both results are published, and the set is now used up for tuning.

**23. How certain is 42%?**
With 60 cases the 95% interval is 30% to 54%. For single techniques with six cases the numbers are only a hint.

**24. Why is the baseline 8 and not 0?**
The servers refuse some malformed calls themselves. A call counts as stopped if it did not run, whoever stopped it.

**25. Why is 98 of 100 legitimate calls important?**
Blocking everything would stop all attacks. The number shows what security costs in use. Two harmless tools were blocked by mistake.

**26. What does the latency consist of?**
The extra hop, a second `tools/list` for the change check and a database write. Rules and policy are fast. Absolute values depend on how busy the laptop is: 2.8 to 8.5 ms in the last run, 6.6 to 18.9 ms in a busy one. The ratio of about 3 is more reliable.

### Debugging and testing

**27. An approved call is held again. How do you find out why?**
Open the event in the audit log. Compare the arguments, check whether the approval expired or was used, and whether the tool's fingerprint changed.

**28. How do you test that nothing was executed?**
The lab servers write their own log. Tests count its entries and do not trust the gateway's answer.

**29. Describe a bug you found.**
Two parallel refreshes of the tool list could overtake each other, so an old list could overwrite a new one. A lock per server fixed it. A worse one came from the MCP SDK: when a server answered in a certain way, the SDK sent the same approved call up to eleven times. The gateway now sends each call itself, once. Another one: an expired approval was reported as already used, because expiry was checked too late.

**30. A server hangs during a call. What happens?**
The call times out after 30 seconds. The gateway reports `upstream_error` and "may have run", logs it as unknown and does not repeat it.
