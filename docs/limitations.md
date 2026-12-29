# Limitations

MCP Shield is experimental. It has no security certification and no known production use.

## Security

- **Detection is incomplete.** The rules missed 35 of 60 unseen malicious tools. No finding does not mean a tool is safe.
- **False alarms happen.** 2 of 60 harmless tools were blocked. A reviewer can accept a tool, and that decision holds until the tool changes.
- **Tool results pass through unread.** They can contain prompt injection.
- **Arguments are not checked for meaning.** A permitted search tool can be used to send data out inside the query. Restrict such arguments with a pattern or require approval.
- **Each call is judged on its own.** There are no budgets, rate limits or rules about sequences.
- **The audit log is not tamper-proof.** Send exports to a separate system if you need stronger evidence.
- **Redaction knows formats and key names.** Other secrets are stored as they are.
- **Tokens are static.** There is no expiry, rotation or OAuth. To revoke a token, change its environment variable and restart the gateway.
- **No independent audit.** The security review was done with an AI tool.
- **A short gap remains** between the last check of a tool definition and the call.
- **Some schemas are refused.** Calls are denied if checking the arguments takes more than 0.5 seconds, or if a schema combines `unevaluatedProperties` with `patternProperties`.

## Function

- Only MCP tools are forwarded. Resources, prompts, sampling and elicitation are not.
- One gateway instance per database host. Several processes on the same machine can share it.
- Argument rules reach top-level arguments only.
- No TLS. Use a reverse proxy.

## Evidence

- All test cases are synthetic, in English apart from a few, and written with machine help. They may be easier or harder than real attacks.
- No language model took part in the tests. They show what a model would receive, not how it would react.
- Latency was measured on one Windows laptop with small local servers.
- The author of the project also designed the evaluation. An independent test would be worth more.
