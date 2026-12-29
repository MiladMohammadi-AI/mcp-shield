# Configuration

One YAML file describes servers, clients and limits. Unknown keys are errors. Relative paths start at the directory of the file.

```yaml
version: 1
database: data/shield.db
policy: policy.yaml
dashboard: frontend/dist          # optional

servers:                          # order matters: earlier servers win name conflicts
  company:
    transport: stdio
    command: ${PYTHON}            # the running Python interpreter
    args: [servers/company.py]
    env: { API_KEY: "${COMPANY_API_KEY}" }
    cwd: .
  remote:
    transport: http
    url: https://mcp.example.com/mcp

clients:                          # agents
  - { id: support-agent, role: operator, token_env: SUPPORT_AGENT_TOKEN }

console:                          # people
  - { id: security-lead, access: admin, token_env: CONSOLE_TOKEN }
```

`${NAME}` inserts an environment variable, and a missing variable stops the start. Tokens are never written in the file, only the name of the variable that holds them. They need at least 24 characters.

## Options

| Key | Default | Meaning |
| --- | --- | --- |
| `inspection.enabled` | `true` | Scan tool metadata |
| `inspection.block_at` | `high` | Lowest severity that blocks a tool: `low`, `medium`, `high` or `critical` |
| `trust.on_first_use` | `true` | Trust new tools without blocking findings. If false, a reviewer accepts each tool |
| `trust.verify_before_call` | `true` | Read the tool definition again before each execution |
| `approval.ttl_seconds` | `600` | Lifetime of a request and of an unused approval |
| `approval.wait_seconds` | `0` | How long a held call stays open before the agent is told to retry |
| `approval.max_pending_per_client` | `20` | Open requests per agent |
| `limits.connect_timeout_seconds` | `20` | Time to start or reach a server |
| `limits.list_timeout_seconds` | `10` | Time to read the tool list of a server |
| `limits.call_timeout_seconds` | `30` | Time for one tool call |
| `limits.max_argument_bytes` | `65536` | Largest argument object |
| `http.allowed_hosts` | localhost names | Accepted `Host` headers, a protection against DNS rebinding |
| `benchmark_results` | none | Benchmark file shown in the dashboard |
| `demo` | `false` | Enables the playground and generates missing tokens. Synthetic data only |

## Console access

| Access | Can |
| --- | --- |
| `viewer` | Read everything and evaluate calls against the running policy |
| `reviewer` | Also approve or reject calls, accept tools, start discovery and test policy drafts |
| `admin` | Also reload the policy file |

## Production notes

- The gateway speaks plain HTTP. Put a reverse proxy with TLS in front of it before you leave localhost.
- Protect the configuration, the policy and the database with file permissions. Whoever can change them controls the gateway.
- Stdio servers run as child processes with the rights of the gateway. Give the gateway its own unprivileged account.
