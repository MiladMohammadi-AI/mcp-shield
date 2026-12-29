"""HTTP service: monitoring API, dashboard files and the Streamable HTTP MCP endpoint."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import Route

from mcp_shield import __version__
from mcp_shield.approval import ApprovalError, ApprovalNotFoundError, ApprovalStatus
from mcp_shield.audit import AuditFilter, redact
from mcp_shield.config import MIN_TOKEN_LENGTH, ConsoleAccess, ConsoleUser, ShieldConfig
from mcp_shield.gateway import ShieldGateway
from mcp_shield.gateway.registry import ToolRecord, ToolStatus
from mcp_shield.gateway.server import TokenTable, build_http_app
from mcp_shield.inspection import RULES
from mcp_shield.models import Identity
from mcp_shield.playground import SCENARIOS, find_scenario, run_scenario, seed_demo
from mcp_shield.policy import PolicyEngine, parse_policy
from mcp_shield.yaml_loader import ConfigurationError

logger = logging.getLogger(__name__)

_ACCESS_ORDER = list(ConsoleAccess)
MAX_BODY = 1_000_000
MAX_DRAFT = 50_000


def require(access: ConsoleAccess) -> Callable[[Request], ConsoleUser]:
    """Build a dependency that admits console users with at least the given access."""

    def dependency(request: Request) -> ConsoleUser:
        table: TokenTable[ConsoleUser] = request.app.state.console_tokens
        user = table.lookup(request.headers.get("authorization"))
        if user is None:
            raise HTTPException(401, "A valid console token is required.", {"WWW-Authenticate": "Bearer"})
        if _ACCESS_ORDER.index(user.access) < _ACCESS_ORDER.index(access):
            raise HTTPException(403, f"This action needs '{access.value}' access.")
        return user

    return dependency


Viewer = Annotated[ConsoleUser, Depends(require(ConsoleAccess.VIEWER))]
Reviewer = Annotated[ConsoleUser, Depends(require(ConsoleAccess.REVIEWER))]
Admin = Annotated[ConsoleUser, Depends(require(ConsoleAccess.ADMIN))]


def refuse_early(request: Request) -> Response | None:
    """Check the token and the announced size. FastAPI alone would read the whole body first."""
    path = request.url.path
    if path.startswith("/api/") and path != "/api/health":
        table: TokenTable[ConsoleUser] = request.app.state.console_tokens
        if table.lookup(request.headers.get("authorization")) is None:
            return JSONResponse(
                {"detail": "A valid console token is required."}, 401, headers={"WWW-Authenticate": "Bearer"}
            )
    if "transfer-encoding" in request.headers:
        return JSONResponse({"detail": "Send a Content-Length instead of a chunked body."}, 411)
    size = request.headers.get("content-length", "0")
    if not size.isdecimal() or int(size) > MAX_BODY:
        return JSONResponse({"detail": f"The request is larger than {MAX_BODY} bytes."}, 413)
    return None


class AuditPage(AuditFilter):
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class AuditExport(AuditFilter):
    format: Literal["json", "csv"] = "json"


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DecisionBody(Body):
    note: str = Field(default="", max_length=500)


class TrustBody(Body):
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class PolicyBody(Body):
    text: str = Field(max_length=MAX_DRAFT)


class SimulationBody(Body):
    role: str = Field(max_length=100)
    tool_ref: str = Field(max_length=300)
    arguments: dict[str, Any] = Field(default_factory=dict)
    text: str | None = Field(default=None, max_length=MAX_DRAFT)
    """Policy draft to evaluate. The running policy is used when it is missing."""


class ScenarioBody(Body):
    id: str


def collect_tokens(config: ShieldConfig) -> tuple[dict[str, Identity], dict[str, ConsoleUser], dict[str, str]]:
    """Read tokens from the environment. In demo mode, missing ones are generated.

    Returns client tokens, console tokens and the generated ones by identity.
    """
    clients: dict[str, Identity] = {}
    console: dict[str, ConsoleUser] = {}
    generated: dict[str, str] = {}

    def token_for(principal: str, variable: str) -> str:
        token = os.environ.get(variable, "")
        if not token and config.demo:
            token = generated[principal] = secrets.token_urlsafe(32)
        if len(token) < MIN_TOKEN_LENGTH:
            raise ConfigurationError(f"{variable} must hold a token of at least {MIN_TOKEN_LENGTH} characters")
        if token in clients or token in console:
            raise ConfigurationError(f"{variable} repeats the token of another identity")
        return token

    for client in config.clients:
        if client.token_env:
            clients[token_for(client.id, client.token_env)] = Identity(client_id=client.id, role=client.role)
    for user in config.console:
        console[token_for(user.id, user.token_env)] = user
    return clients, console, generated


def _tool_view(record: ToolRecord, gateway: ShieldGateway) -> dict[str, Any]:
    ref = record.spec.ref
    engine = gateway.policy_engine
    return {
        **record.model_dump(mode="json"),
        "ref": ref,
        "exposed_name": record.spec.exposed_name,
        "operation": engine.operation(ref).value,
        "roles": [role for role in engine.policy.roles if engine.may_ever_call(role, ref)],
    }


def create_app(config: ShieldConfig, *, seed: bool = False) -> FastAPI:
    client_tokens, console_tokens, generated = collect_tokens(config)
    gateway = ShieldGateway(config)
    mcp_app, mcp_server = build_http_app(gateway, TokenTable(client_tokens), config.http.allowed_hosts)

    async def housekeeping() -> None:
        while True:
            await asyncio.sleep(5)
            try:
                gateway.approvals.expire_due()
            except Exception:
                logger.exception("Expiring approvals failed")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            await stack.enter_async_context(gateway)
            await stack.enter_async_context(mcp_server.session_manager.run())
            if seed and config.demo:
                await seed_demo(gateway)
            task = asyncio.create_task(housekeeping())
            try:
                yield
            finally:
                task.cancel()

    app = FastAPI(
        title="MCP Shield API",
        version=__version__,
        description="Monitoring and approval API of the MCP Shield gateway.",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.gateway = gateway
    app.state.console_tokens = TokenTable(console_tokens)
    app.state.generated_tokens = generated
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.http.allowed_hosts)

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Refuse a request before its body is read, and set security headers on every answer."""
        response = refuse_early(request) or await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # --- status ---------------------------------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Liveness probe. Open to everyone, so it says nothing about the installation."""
        gateway.database.query("SELECT 1")
        return {"status": "ok"}

    @app.get("/api/session")
    def session(user: Viewer) -> dict[str, Any]:
        return {"id": user.id, "access": user.access, "demo": config.demo, "version": __version__}

    @app.get("/api/system")
    def system(user: Viewer) -> dict[str, Any]:
        database = Path(gateway.database.path)
        return {
            "version": __version__,
            "python": platform.python_version(),
            "platform": platform.system(),
            "uptime_seconds": time.time() - gateway.started_at,
            "database": {
                "status": "ok",
                "size_bytes": database.stat().st_size if database.exists() else 0,
                "events": gateway.audit.search(limit=1)[1],
            },
            "policy": {"name": gateway.policy_engine.policy.name, "loaded_at": gateway.policy_loaded_at},
            "inspection": {**config.inspection.model_dump(mode="json"), "rules": len(RULES)},
            "trust": config.trust.model_dump(mode="json"),
            "approval": config.approval.model_dump(mode="json"),
            "servers": [
                {
                    "id": server_id,
                    "transport": connection.config.transport,
                    "connected": connection.connected,
                    "protocol_version": connection.protocol_version,
                    "error": redact(connection.last_error),
                    "tools": sum(1 for item in gateway.registry.records() if item.spec.server == server_id),
                }
                for server_id, connection in gateway.connections.items()
            ],
        }

    @app.get("/api/overview")
    def overview(user: Viewer, hours: Annotated[float, Query(gt=0, le=720)] = 24) -> dict[str, Any]:
        since = time.time() - hours * 3600
        records = gateway.registry.records()
        findings = [finding for record in records for finding in record.findings]
        severities: dict[str, int] = {}
        for finding in findings:
            severities[finding.severity.value] = severities.get(finding.severity.value, 0) + 1
        return {
            "calls": gateway.audit.overview(since),
            "timeline": gateway.audit.timeline(since),
            "pending_approvals": gateway.approvals.count_pending(),
            "findings": {"total": len(findings), "by_severity": severities},
            "tools": {
                "total": len(records),
                "by_status": {
                    status.value: sum(1 for item in records if item.status is status) for status in ToolStatus
                },
            },
            "recent": [event.model_dump(mode="json") for event in gateway.audit.search(limit=8)[0]],
        }

    # --- tools and findings ---------------------------------------------------------------------

    @app.get("/api/tools")
    def tools(user: Viewer) -> list[dict[str, Any]]:
        return [_tool_view(record, gateway) for record in gateway.registry.records()]

    @app.post("/api/tools/refresh")
    async def refresh(user: Reviewer) -> dict[str, Any]:
        """Discover the tools of all servers again."""
        return {"errors": await gateway.registry.refresh_all(), "tools": len(gateway.registry.records())}

    @app.post("/api/tools/{server}/{tool:path}/trust")
    async def trust(server: str, tool: str, body: TrustBody, user: Reviewer) -> dict[str, Any]:
        """Accept one exact tool definition, including its findings."""
        try:
            return _tool_view(gateway.registry.trust(f"{server}/{tool}", body.fingerprint, user.id), gateway)
        except KeyError as error:
            raise HTTPException(404, "No such tool.") from error
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.get("/api/findings")
    def findings(user: Viewer) -> list[dict[str, Any]]:
        return [
            {**finding.model_dump(mode="json"), "tool_status": record.status.value}
            for record in gateway.registry.records()
            for finding in record.findings
        ]

    @app.get("/api/rules")
    def rules(user: Viewer) -> list[dict[str, str]]:
        return [
            {
                "id": rule.id,
                "title": rule.title,
                "category": rule.category.value,
                "severity": rule.severity.value,
                "strength": rule.strength.value,
                "explanation": rule.explanation,
            }
            for rule in RULES
        ]

    # --- approvals ------------------------------------------------------------------------------

    @app.get("/api/approvals")
    def approvals(user: Viewer, status: ApprovalStatus | None = None) -> list[dict[str, Any]]:
        return [item.model_dump(mode="json") for item in gateway.approvals.list_approvals(status)]

    @app.post("/api/approvals/{approval_id}/{decision}")
    def decide(
        approval_id: str, decision: Literal["approve", "reject"], body: DecisionBody, user: Reviewer
    ) -> dict[str, Any]:
        try:
            approval = gateway.approvals.decide(
                approval_id, reviewer=user.id, approve=decision == "approve", note=body.note
            )
        except ApprovalNotFoundError as error:
            raise HTTPException(404, "No such request.") from error
        except ApprovalError as error:
            raise HTTPException(409, str(error)) from error
        return approval.model_dump(mode="json")

    # --- audit ----------------------------------------------------------------------------------

    @app.get("/api/audit")
    def audit(user: Viewer, page: Annotated[AuditPage, Query()]) -> dict[str, Any]:
        events, total = gateway.audit.search(page, limit=page.limit, offset=page.offset)
        return {"total": total, "events": [event.model_dump(mode="json") for event in events]}

    @app.get("/api/audit/export")
    def export(user: Viewer, criteria: Annotated[AuditExport, Query()]) -> Response:
        media = "application/json" if criteria.format == "json" else "text/csv; charset=utf-8"
        return Response(
            gateway.audit.export(criteria, criteria.format),
            media_type=media,
            headers={"Content-Disposition": f'attachment; filename="mcp-shield-audit.{criteria.format}"'},
        )

    @app.get("/api/audit/{event_id}")
    def audit_event(event_id: str, user: Viewer) -> dict[str, Any]:
        event = gateway.audit.get(event_id)
        if event is None:
            raise HTTPException(404, "No such event.")
        related, _ = gateway.audit.search(AuditFilter(correlation_id=event.correlation_id), limit=50)
        return {
            "event": event.model_dump(mode="json"),
            "related": [item.model_dump(mode="json") for item in reversed(related)],
        }

    # --- policy ---------------------------------------------------------------------------------

    @app.get("/api/policy")
    def policy(user: Viewer) -> dict[str, Any]:
        engine = gateway.policy_engine
        refs = [record.spec.ref for record in gateway.registry.records()]
        return {
            "source": config.policy.read_text(encoding="utf-8") if config.policy.exists() else "",
            "loaded_at": gateway.policy_loaded_at,
            "policy": engine.policy.model_dump(mode="json", exclude_unset=True),
            "matrix": [
                {
                    "tool_ref": ref,
                    "operation": engine.operation(ref).value,
                    "roles": {role: engine.may_ever_call(role, ref) for role in engine.policy.roles},
                }
                for ref in refs
            ],
        }

    @app.post("/api/policy/validate")
    def validate(body: PolicyBody, user: Reviewer) -> dict[str, Any]:
        """Check a draft. Nothing is saved: the policy file is the only source of truth."""
        try:
            draft = parse_policy(body.text, "draft")
        except ConfigurationError as error:
            return {"valid": False, "error": str(error)}
        return {"valid": True, "name": draft.name, "roles": list(draft.roles)}

    @app.post("/api/policy/simulate")
    def simulate(body: SimulationBody, user: Viewer) -> dict[str, Any]:
        """Evaluate a call against the running policy, or a reviewer's draft, without executing anything."""
        if body.text and user.access is ConsoleAccess.VIEWER:
            raise HTTPException(403, "Testing a draft needs 'reviewer' access.")
        try:
            engine = PolicyEngine(parse_policy(body.text, "draft")) if body.text else gateway.policy_engine
        except ConfigurationError as error:
            raise HTTPException(422, str(error)) from error
        return engine.evaluate(body.role, body.tool_ref, body.arguments).model_dump(mode="json")

    @app.post("/api/policy/reload")
    def reload_policy(user: Admin) -> dict[str, Any]:
        try:
            gateway.reload_policy(user.id)
        except ConfigurationError as error:
            raise HTTPException(422, f"The running policy stays in force. {error}") from error
        return {"name": gateway.policy_engine.policy.name, "loaded_at": gateway.policy_loaded_at}

    # --- benchmark and playground ---------------------------------------------------------------

    @app.get("/api/benchmark")
    def benchmark(user: Viewer) -> Any:
        path = config.benchmark_results
        if path is None or not path.exists():
            raise HTTPException(404, "No benchmark results. Run: python -m benchmarks.run")
        return json.loads(path.read_text(encoding="utf-8"))

    def demo_only() -> None:
        if not config.demo:
            raise HTTPException(404, "The playground is available in demo mode only.")

    @app.get("/api/playground", dependencies=[Depends(demo_only)])
    def scenarios(user: Viewer) -> list[dict[str, Any]]:
        result = []
        for scenario in SCENARIOS:
            record = gateway.registry.get(f"{scenario.server}/{scenario.tool}")
            result.append(
                {**scenario.model_dump(mode="json"), "metadata": _tool_view(record, gateway) if record else None}
            )
        return result

    @app.post("/api/playground/run", dependencies=[Depends(demo_only)])
    async def run(body: ScenarioBody, user: Reviewer) -> dict[str, Any]:
        scenario = find_scenario(body.id)
        if scenario is None:
            raise HTTPException(404, "No such scenario.")
        outcome = await run_scenario(gateway, scenario)
        policy = outcome.model_dump(mode="json")
        policy["result"] = redact(policy["result"])
        return policy

    # --- MCP endpoint and dashboard -------------------------------------------------------------

    app.router.routes.append(Route("/mcp", endpoint=mcp_app))
    dashboard = config.dashboard
    if dashboard is not None and (dashboard / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dashboard / "assets"), name="assets")
        # Collected once: a request can only name a known file and never reaches the file system.
        files = {item.relative_to(dashboard).as_posix(): item for item in dashboard.rglob("*") if item.is_file()}

        @app.get("/{path:path}", include_in_schema=False)
        def page(path: str) -> Response:
            """Serve a dashboard file, or the application shell for client-side routes."""
            if path.startswith("api/"):
                return JSONResponse({"detail": "Not found"}, 404)
            return FileResponse(files.get(path, dashboard / "index.html"))

    else:

        @app.get("/", include_in_schema=False)
        def missing() -> Response:
            return PlainTextResponse("The dashboard is not built. Run: npm --prefix frontend run build")

    return app
