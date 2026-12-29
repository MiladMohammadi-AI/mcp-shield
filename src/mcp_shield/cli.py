"""Command line interface."""

from __future__ import annotations

import argparse
import asyncio
import io
import logging
import secrets
import sys
from pathlib import Path

from mcp_shield import __version__
from mcp_shield.config import ShieldConfig, load_config
from mcp_shield.gateway import ShieldGateway
from mcp_shield.gateway.registry import ToolStatus
from mcp_shield.gateway.server import run_stdio
from mcp_shield.models import Identity
from mcp_shield.policy import PolicyEngine, load_policy
from mcp_shield.yaml_loader import ConfigurationError

DEFAULT_CONFIG = Path("config/demo.yaml")


def _serve(config: ShieldConfig, host: str, port: int, seed: bool) -> int:
    import uvicorn

    from mcp_shield.api import create_app

    app = create_app(config, seed=seed)
    generated: dict[str, str] = app.state.generated_tokens
    shown = "127.0.0.1" if host == "0.0.0.0" else host  # noqa: S104 - comparison only
    lines = [f"MCP Shield {__version__}", f"  MCP endpoint  http://{shown}:{port}/mcp"]
    for user in config.console:
        token = generated.get(user.id)
        lines.append(f"  Dashboard     http://{shown}:{port}/" + (f"#token={token}" if token else ""))
    lines.extend(
        f"  Client token  {client.id}: {generated[client.id]}" for client in config.clients if client.id in generated
    )
    if config.demo:
        lines.append("  Demo mode: synthetic data only. Generated tokens change at every start.")
    print("\n".join(lines), file=sys.stderr, flush=True)
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


async def _stdio(config: ShieldConfig, client_id: str) -> int:
    client = config.client(client_id)
    async with ShieldGateway(config) as gateway:
        await run_stdio(gateway, Identity(client_id=client.id, role=client.role))
    return 0


def _printable(text: str) -> str:
    """Escape control characters, so that a server cannot rewrite the terminal output about itself."""
    return "".join(char if char.isprintable() else f"\\u{{{ord(char):x}}}" for char in text)


async def _inspect(config: ShieldConfig) -> int:
    """Scan all configured servers without touching the stored trust decisions."""
    async with ShieldGateway(config.model_copy(update={"database": Path(":memory:")})) as gateway:
        records = gateway.registry.records()
        for record in records:
            print(f"{record.status.value:<10} {_printable(record.spec.ref)}")
            for finding in record.findings:
                place, evidence = _printable(finding.location), _printable(finding.evidence)
                print(f"    {finding.severity.value:<13} {finding.rule_id}  {place}: {evidence}")
        offline = [server_id for server_id, item in gateway.connections.items() if not item.connected]
    for server_id in offline:
        print(f"offline    {server_id}")
    blocked = sum(1 for record in records if record.status is ToolStatus.BLOCKED)
    print(f"\n{len(records)} tools, {blocked} blocked, {len(offline)} servers offline")
    return 1 if blocked or offline else 0


def _validate(path: Path) -> int:
    config = load_config(path)
    policy = load_policy(config.policy)
    roles = {client.role for client in config.clients}
    if unknown := sorted(roles - set(PolicyEngine(policy).policy.roles)):
        raise ConfigurationError(f"clients use roles that the policy does not define: {unknown}")
    print(f"Valid: {len(config.servers)} servers, {len(config.clients)} clients, policy '{policy.name}'")
    return 0


def _reset(config: ShieldConfig, confirmed: bool) -> int:
    files = [Path(f"{config.database}{suffix}") for suffix in ("", "-wal", "-shm")]
    present = [path for path in files if path.exists()]
    if not present:
        print("There is no database to delete.")
        return 0
    if not confirmed:
        print(f"This deletes the audit log, approvals and trust decisions in {config.database}. Add --yes to continue.")
        return 2
    for path in present:
        path.unlink()
    print(f"Deleted {config.database}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mcp-shield", description="Security gateway for AI agents that use MCP.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text, description=text)
        command.add_argument("-c", "--config", type=Path, default=DEFAULT_CONFIG, help="configuration file")
        return command

    for name, text in (
        ("serve", "Run the dashboard, the API and the Streamable HTTP MCP endpoint."),
        ("demo", "Like serve, and fill an empty demo database by running every playground scenario."),
    ):
        command = add(name, text)
        command.add_argument("--host", default="127.0.0.1")
        command.add_argument("--port", type=int, default=8787)
    add("stdio", "Run the gateway on stdin and stdout for a local MCP client.").add_argument(
        "--client", required=True, help="client ID from the configuration"
    )
    add("inspect", "Scan the tools of all configured servers. Exits with 1 if anything is blocked or offline.")
    add("validate", "Check the configuration and the policy.")
    add("reset-db", "Delete the local database.").add_argument("--yes", action="store_true", help="confirm deletion")
    commands.add_parser("token", help="Print a new random token.")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    # stdout belongs to the MCP protocol in stdio mode, so logs always go to stderr.
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    if arguments.command != "stdio" and isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")  # evidence can hold text a Windows console cannot print
    try:
        if arguments.command == "token":
            print(secrets.token_urlsafe(32))
            return 0
        if arguments.command == "validate":
            return _validate(arguments.config)
        config = load_config(arguments.config)
        if arguments.command in ("serve", "demo"):
            return _serve(config, arguments.host, arguments.port, seed=arguments.command == "demo")
        if arguments.command == "stdio":
            return asyncio.run(_stdio(config, arguments.client))
        if arguments.command == "inspect":
            return asyncio.run(_inspect(config))
        return _reset(config, arguments.yes)
    except ConfigurationError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
