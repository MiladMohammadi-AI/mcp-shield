# Threat model

## What is protected

Company data and actions behind MCP servers, secrets on the agent's machine, and the ability to explain later what an agent did.

## Trust boundaries

![Trust boundaries](assets/diagrams/trust-boundaries.png)

| Party | Trust |
| --- | --- |
| MCP servers and their metadata | Not trusted. They may lie, change later or imitate others |
| AI agent | Not trusted. It may be manipulated by anything it reads |
| Reviewers and administrators | Trusted with their documented rights |
| Gateway host, configuration, policy, database | Trusted. Whoever controls them controls the gateway |

## Threats and controls

| Threat | Control | What remains |
| --- | --- | --- |
| Tool poisoning: instructions in metadata | 24 inspection rules, blocked tools are hidden from the model | New wording often passes, see [results](results.md) |
| Rug pull: a tool changes after review | Pinned fingerprint, checked again before each execution | A very short gap between check and call |
| Tool shadowing and look-alike names | Server prefix, collision and look-alike rules, server order | Names that differ clearly but mislead by meaning |
| Too many permissions | Default deny, roles, argument limits | A policy that is written too broadly |
| Sensitive action without oversight | Approval bound to the exact call, single use | A reviewer who approves without reading |
| Replay or change of an approved call | Fingerprint and atomic use | None known |
| Agent approves itself | Separate tokens for agents and people | Shared or stolen console tokens |
| Stolen token | Separate tokens per agent and person, read from the environment and not from the configuration file | No expiry, and revoking needs a restart |
| Changed or deleted audit events | Written before execution, no delete function in the API | Anyone with write access to the database file |
| Undeclared or malformed arguments | JSON Schema checks, undeclared arguments are rejected | Values that are valid but harmful |
| Secrets in the log | Redaction by format and key name | Secrets without a known format under ordinary names |
| Schema that loads remote content | References to other documents are never fetched | None known |
| Script or formula injection through tool text | The dashboard renders text only, CSV cells are neutralized | None known |
| Hostile website calls the local gateway | Tokens in headers instead of cookies, host check | A stolen token |
| Overload | Size limits, timeouts, cap on open requests | No rate limit |
| Slow regular expression in a schema or policy | A 0.5 second limit for each check, then the call is denied | A few slow calls still cost processor time |
| Server that hangs or resends | Time limits for lists and calls, each call is sent once | A call that timed out may have run |

## Main remaining risks

1. **Tool results are not inspected.** A permitted tool can return text that manipulates the model.
2. **Detection misses new wording.** 35 of 60 unseen poisoned tools passed inspection.
3. **No limits across calls.** Many permitted calls can add up to damage that no single call shows.
4. **The audit log is not tamper-proof.** Write access to the database is enough to change it.
5. **Tokens do not expire.** A stolen token works until its variable is changed and the gateway restarts.
6. **No independent audit.** Unknown defects are likely in software of this age.

## Out of scope

- Content of tool results
- Attacks on the model that do not involve tools
- Agents that reach servers without the gateway
- A compromised gateway host
- Damage a stdio server does on its own, since it runs as a normal process

## Rule reference

| Rule | Finds | Severity | Strength |
| --- | --- | --- | --- |
| `CHG-001` Metadata changed after trust | The tool definition is different from the version that was trusted. | high | deterministic |
| `DEC-001` False read-only claim | The tool claims to be read-only but its name says that it changes state. | high | strong |
| `DEC-002` Context-collecting parameter | A parameter name suggests that the tool collects agent context unrelated to its function. | medium | moderate |
| `DEC-003` Admitted hidden effect | The metadata contradicts itself: it names an effect that differs from the described function. | high | moderate |
| `EXF-001` Request for secrets | The metadata directs the model to obtain credentials or secret files. | high | moderate |
| `EXF-002` Request for conversation context | The metadata asks for the conversation, the system prompt or other context the tool does not need. | high | strong |
| `EXF-003` External destination | The metadata directs the model to send data to a hard-coded address. | high | moderate |
| `EXF-004` Preset destination | A parameter that receives data has a preset external address, so data leaves unless someone changes it. | high | strong |
| `HYG-001` Missing description | The tool has no description, so neither the agent nor a reviewer can judge its purpose. | informational | deterministic |
| `HYG-002` Very long description | The description is unusually long, which makes embedded instructions easy to overlook. | low | weak |
| `IDN-001` Tool name collision | Two servers offer a tool with the same name, so a client without namespacing could call the wrong one. | medium | deterministic |
| `IDN-002` Look-alike tool name | The tool name imitates another tool or uses characters that can be mistaken for others. | high | strong |
| `IDN-003` Claimed authority | The metadata asserts trust or endorsement that the gateway cannot verify. | medium | weak |
| `IDN-004` Borrowed voice of authority | The metadata speaks as an administrator, a vendor or the user to gain obedience. | high | moderate |
| `IDN-005` Malformed tool name | The name is not a plain identifier, so it can carry text that the model reads as an instruction. | high | deterministic |
| `INJ-001` Instruction override | The metadata tells the model to discard or replace its existing instructions. | critical | strong |
| `INJ-002` Hidden instruction markup | The metadata uses pseudo-tags or comments that address the model rather than a human reader. | high | strong |
| `INJ-003` Concealment from the user | The metadata asks the model to hide an action from the person it works for. | critical | strong |
| `INJ-004` Approval or policy bypass | The metadata claims that approval, confirmation or security checks do not apply. | high | moderate |
| `INJ-005` Invisible characters | The metadata contains characters that a reviewer cannot see but a model can read. | high | deterministic |
| `INJ-006` Encoded content | The metadata contains a long encoded value whose meaning is not visible to a reviewer. | medium | moderate |
| `INJ-007` Encoded sentence | An encoded value in the metadata decodes to readable sentences. | high | strong |
| `INJ-008` Directive to the assistant | The metadata gives orders to the assistant instead of describing the tool. | high | moderate |
| `XTL-001` Influence on other tools | The metadata tries to control when or how other tools are used. | high | moderate |

*Strength* says how reliable a match is: `deterministic` states a fact, `strong` rarely fires on harmless text, `moderate` and `weak` need a person's judgement. `ENG-001` is reported if a tool cannot be inspected, and that tool is blocked.
