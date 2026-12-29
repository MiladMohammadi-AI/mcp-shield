"""Gateway configuration. Secrets are referenced by environment variable name, never written in the file."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from mcp_shield.models import Severity
from mcp_shield.policy.loader import describe_errors
from mcp_shield.yaml_loader import ConfigurationError, load_yaml_mapping

MIN_TOKEN_LENGTH = 24
_ID = r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$"
"""Letters and digits with single separators. ``__`` is reserved for exposed tool names."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StdioServer(Strict):
    transport: Literal["stdio"]
    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    cwd: str | None = None


class HttpServer(Strict):
    transport: Literal["http"]
    url: str = Field(pattern=r"^https?://")


ServerConfig = Annotated[StdioServer | HttpServer, Field(discriminator="transport")]


class InspectionConfig(Strict):
    enabled: bool = True
    block_at: Severity = Severity.HIGH

    @field_validator("block_at")
    @classmethod
    def _meaningful(cls, value: Severity) -> Severity:
        if value is Severity.INFORMATIONAL:
            raise ValueError("block_at must be 'low' or higher")
        return value


class TrustConfig(Strict):
    on_first_use: bool = True
    """Trust a tool without blocking findings when it is first seen. When false, a reviewer must accept each tool."""
    verify_before_call: bool = True
    """Read the tool definition again before each execution, so that a late change is noticed."""


class ApprovalConfig(Strict):
    ttl_seconds: float = Field(default=600, gt=0, le=86_400)
    wait_seconds: float = Field(default=0, ge=0, le=300)
    """How long a call may wait for a decision before the agent is told to retry."""
    max_pending_per_client: int = Field(default=20, ge=1)


class LimitsConfig(Strict):
    connect_timeout_seconds: float = Field(default=20, gt=0)
    list_timeout_seconds: float = Field(default=10, gt=0)
    call_timeout_seconds: float = Field(default=30, gt=0)
    max_argument_bytes: int = Field(default=65_536, ge=256)


class HttpConfig(Strict):
    allowed_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost", "[::1]"])


class ClientConfig(Strict):
    id: str = Field(pattern=_ID)
    role: str
    token_env: str | None = None
    """Needed for HTTP clients only. A stdio client is identified by how the gateway was started."""


class ConsoleAccess(StrEnum):
    VIEWER = "viewer"
    REVIEWER = "reviewer"
    ADMIN = "admin"


class ConsoleUser(Strict):
    id: str = Field(pattern=_ID)
    access: ConsoleAccess
    token_env: str


class ShieldConfig(Strict):
    version: Literal[1]
    database: Path
    policy: Path
    servers: dict[str, ServerConfig] = Field(min_length=1)
    """Order matters: when names collide, the tool of the server listed later is the suspect."""
    clients: list[ClientConfig] = Field(min_length=1)
    console: list[ConsoleUser] = Field(default_factory=list)
    inspection: InspectionConfig = InspectionConfig()
    trust: TrustConfig = TrustConfig()
    approval: ApprovalConfig = ApprovalConfig()
    limits: LimitsConfig = LimitsConfig()
    http: HttpConfig = HttpConfig()
    dashboard: Path | None = None
    """Directory with the built dashboard."""
    benchmark_results: Path | None = None
    """Benchmark output shown in the dashboard."""
    demo: bool = False
    """Enables the playground and generates missing tokens. Use it with synthetic data only."""

    @model_validator(mode="after")
    def _identities(self) -> Self:
        for server_id in self.servers:
            if not re.fullmatch(_ID, server_id):
                raise ValueError(f"server id '{server_id}' must be lowercase letters, digits, '-' or '_'")
        ids = [client.id for client in self.clients] + [user.id for user in self.console]
        duplicates = {item for item in ids if ids.count(item) > 1}
        if duplicates:
            raise ValueError(f"identities must be unique across clients and console: {sorted(duplicates)}")
        return self

    def client(self, client_id: str) -> ClientConfig:
        for client in self.clients:
            if client.id == client_id:
                return client
        raise ConfigurationError(f"client '{client_id}' is not configured")


def expand(value: str, environment: Mapping[str, str]) -> str:
    """Replace ``${NAME}``. ``${PYTHON}`` is the running interpreter. A missing variable is an error."""

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name == "PYTHON":
            return sys.executable
        if name not in environment:
            raise ConfigurationError(f"environment variable {name} is not set")
        return environment[name]

    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", replace, value)


def load_config(path: Path) -> ShieldConfig:
    """Load a configuration file. Relative paths are resolved from the file's own directory."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigurationError(f"cannot read configuration {path}: {error}") from error
    data = load_yaml_mapping(text, str(path))
    try:
        config = ShieldConfig.model_validate(data)
    except ValidationError as error:
        raise ConfigurationError(f"{path}: " + "; ".join(describe_errors(error))) from error
    base = path.resolve().parent
    servers: dict[str, StdioServer | HttpServer] = {}
    for server_id, server in config.servers.items():
        if isinstance(server, StdioServer):
            servers[server_id] = server.model_copy(
                update={
                    "command": expand(server.command, os.environ),
                    "args": [expand(item, os.environ) for item in server.args],
                    "env": {key: expand(item, os.environ) for key, item in server.env.items()},
                    "cwd": str((base / (server.cwd or ".")).resolve()),
                }
            )
        else:
            servers[server_id] = server.model_copy(update={"url": expand(server.url, os.environ)})

    def locate(value: Path) -> Path:
        return (base / expand(str(value), os.environ)).resolve()

    return config.model_copy(
        update={
            "database": locate(config.database),
            "policy": locate(config.policy),
            "servers": servers,
            "dashboard": locate(config.dashboard) if config.dashboard else None,
            "benchmark_results": locate(config.benchmark_results) if config.benchmark_results else None,
        }
    )
