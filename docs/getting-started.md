# Getting started

## Installation

### Native, on Windows, Linux or macOS

Requirements: Python 3.12 or newer. Node.js 22.12 or newer is needed only to build the dashboard.

```powershell
git clone https://github.com/MiladMohammadi-AI/mcp-shield.git
cd mcp-shield
python -m venv .venv
.venv\Scripts\activate          # Linux and macOS: source .venv/bin/activate
pip install -e . -c constraints.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

`constraints.txt` holds the tested version of every dependency.

### Docker

```powershell
copy .env.example .env          # Linux and macOS: cp .env.example .env
```

Set the four tokens in `.env`. Create each one with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Then start the stack:

```powershell
docker compose up --build
```

The container runs as an unprivileged user on a read-only file system. The database lives in the volume `shield-data`. Port 8787 is published on localhost only. Change it with `SHIELD_PORT`.

## Quick start

```powershell
mcp-shield demo
```

The command starts four local MCP servers with made-up data and prints a dashboard link that contains a sign-in token. With Docker, open `http://127.0.0.1:8787` and enter your `SHIELD_CONSOLE_TOKEN`.

Try this walkthrough:

1. Open **Playground**, choose *Poisoned tool description* and run it. The call is blocked, and you see the evidence.
2. Run *Refund that needs approval*. The call is held.
3. Open **Approvals**, read the arguments and approve once.
4. Run the same scenario again. It runs now. A third run is held again, because an approval works once.
5. Open **Audit log** to see every step.

![Playground](assets/screenshots/playground.png)

To use the gateway with your own agent and servers, continue with [MCP integration](mcp-integration.md).

## Commands

| Command | Purpose |
| --- | --- |
| `mcp-shield demo` | Dashboard, API and MCP endpoint, plus sample events in an empty database |
| `mcp-shield serve -c file.yaml` | The same without sample events |
| `mcp-shield stdio -c file.yaml --client ID` | Gateway on stdin and stdout for a local MCP client |
| `mcp-shield inspect -c file.yaml` | Scan all configured servers. Exits with 1 if a tool is blocked or a server is offline |
| `mcp-shield validate -c file.yaml` | Check configuration and policy without starting servers |
| `mcp-shield token` | Create a random token |
| `mcp-shield reset-db -c file.yaml --yes` | Delete the database |

Without `-c`, all commands use `config/demo.yaml` in the current directory.

## Reset the database

Stop the gateway first. `mcp-shield reset-db --yes` then deletes the audit log, approvals and trust decisions. With Docker, `docker compose down --volumes` does the same. Neither can be undone, so export the audit log first if you need it.

## Troubleshooting

| Problem | Solution |
| --- | --- |
| `mcp-shield` is not found | Activate the virtual environment, or run `python -m mcp_shield` |
| `cannot read configuration config\demo.yaml` | Run the command in the repository directory, or pass `-c` with a full path |
| The start page says the dashboard is not built | Run `npm --prefix frontend ci` and `npm --prefix frontend run build` |
| Port 8787 is in use | Add `--port 8790`, or set `SHIELD_PORT` for Docker |
| `Invalid host header` | Add the host name to `http.allowed_hosts` in the configuration |
| Demo tokens stopped working after a restart | Generated tokens change at every start. Set the `SHIELD_*_TOKEN` variables to keep them |
| A server shows as offline | Open **System health** for the last error, and test its command in a terminal |
| A tool is missing for the agent | Check its status in **Tool inventory**. It may be blocked, changed or not permitted for that role |
| Docker reports `set a token` | Copy `.env.example` to `.env` and fill in all four tokens |
