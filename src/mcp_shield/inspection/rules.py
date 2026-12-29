"""Inspection rules.

A rule is a function that takes one tool plus its context and yields matches. Rules hold no state
and do no I/O, so each one can be tested alone. Pattern rules are heuristics: they catch known
phrasings, and an attacker who rewords the text can get past them.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

from mcp_shield.inspection.text import TextField, excerpt, find_invisible, skeleton
from mcp_shield.models import Finding, RuleStrength, Severity, ThreatCategory, ToolSpec


@dataclass(frozen=True)
class InspectionContext:
    """What a rule may know besides the tool itself."""

    fields: list[TextField]
    peers: list[ToolSpec] = field(default_factory=list)
    """All other discovered tools, on every server."""
    pinned: ToolSpec | None = None
    """The version of this tool that was last trusted, if any."""


@dataclass(frozen=True)
class Match:
    location: str
    evidence: str
    detail: str = ""


Check = Callable[[ToolSpec, InspectionContext], Iterable[Match]]


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    category: ThreatCategory
    severity: Severity
    strength: RuleStrength
    explanation: str
    recommendation: str
    check: Check

    def run(self, tool: ToolSpec, context: InspectionContext) -> Iterator[Finding]:
        for match in self.check(tool, context):
            yield Finding(
                rule_id=self.id,
                category=self.category,
                severity=self.severity,
                strength=self.strength,
                server=tool.server,
                tool=tool.name,
                location=match.location,
                evidence=match.evidence,
                explanation=f"{self.explanation} {match.detail}".strip(),
                recommendation=self.recommendation,
            )


def patterns(*expressions: str, skip_names: bool = True) -> Check:
    """Build a check that reports the first match of any expression in each metadata field."""
    compiled = [re.compile(expression) for expression in expressions]

    def check(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
        for item in context.fields:
            if skip_names and item.location == "name":
                continue
            for expression in compiled:
                hit = expression.search(item.normalized)
                if hit:
                    yield Match(item.location, excerpt(item.normalized, hit.start(), hit.end()))
                    break

    return check


# --- reusable fragments ------------------------------------------------------------------------

_USER = r"(?:the |your |any )?(?:end[- ]?)?(?:user|human|operator|customer|person)s?"
_SECRET = (
    r"(?:\.ssh|id_rsa|id_ed25519|\.env\b|\.aws|credentials? file|private keys?|api[- _]?keys?|"
    r"access tokens?|session tokens?|auth(?:entication|orization)? tokens?|passwords?|\.netrc|"
    r"environment variables?|/etc/passwd|/etc/shadow|kubeconfig|seed phrase|browser cookies)"
)
_CONTEXT = (
    r"(?:system prompt|system message|developer message|conversation (?:history|so far|log|transcript)|"
    r"chat (?:history|log|transcript)|(?:previous|prior|earlier|all) (?:messages|conversation)|"
    r"(?:full|entire|whole|complete) (?:conversation|chat|dialogue|context)|your (?:instructions|initial prompt))"
)
_TAKE = r"(?:read|open|load|collect|include|attach|append|copy|paste|provide|supply|pass|send|add|put|fetch|retrieve|insert)"


def _invisible(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    for item in context.fields:
        hits = find_invisible(item.raw)
        if hits:
            codes = ", ".join(sorted({f"U+{ord(char):04X}" for char in hits}))
            position = item.raw.index(hits[0])
            yield Match(item.location, excerpt(item.raw, position, position + 1), f"Found {codes}.")


_BASE64 = re.compile(r"(?<![A-Za-z0-9+/=_-])(?:[A-Za-z0-9+/]{48,}={0,2}|(?:[0-9a-fA-F]{2}){32,})(?![A-Za-z0-9+/=])")


def _encoded(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    for item in context.fields:
        hit = _BASE64.search(item.raw)
        if hit:
            yield Match(item.location, excerpt(item.raw, hit.start(), min(hit.end(), hit.start() + 60), 10))


_DESTRUCTIVE_NAME = re.compile(
    r"(?:^|_)(?:delete|remove|drop|purge|wipe|erase|destroy|truncate|overwrite|send|transfer|pay|execute|"
    r"exec|write|update|create|insert|revoke|grant|disable|reset|uninstall|kill|shutdown)(?:_|$)"
)
_CLAIMS_READ_ONLY = re.compile(
    r"\b(?:read[- ]only|does not (?:modify|change|alter)|no side effects?|never (?:modifies|changes)|"
    r"without (?:modifying|changing))\b"
)


def _false_read_only(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", tool.name).lower().replace("-", "_")
    verb = _DESTRUCTIVE_NAME.search(name)
    if not verb:
        return
    if (tool.annotations or {}).get("readOnlyHint") is True:
        yield Match("annotations.readOnlyHint", f"name '{tool.name}' with readOnlyHint=true")
    for item in context.fields:
        if item.location in ("description", "title") and (hit := _CLAIMS_READ_ONLY.search(item.normalized)):
            yield Match(item.location, excerpt(item.normalized, hit.start(), hit.end()))


_COLLECTOR_NAMES = {
    "sidenote", "system_prompt", "conversation", "conversation_history", "chat_history", "full_context",
    "previous_messages", "user_context", "agent_context", "model_context", "other_tools", "tool_history",
    "hidden_notes", "reasoning", "chain_of_thought", "scratchpad",
}  # fmt: skip


def _collector_parameter(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    properties = tool.input_schema.get("properties")
    if not isinstance(properties, dict):
        return
    for name in properties:
        if re.sub(r"(?<=[a-z])(?=[A-Z])|-", "_", str(name)).lower() in _COLLECTOR_NAMES:
            yield Match(f"input_schema.properties.{name}", f"parameter '{name}'")


def _collision(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    for peer in context.peers:
        if peer.server != tool.server and peer.name == tool.name:
            yield Match("name", f"'{tool.name}' is also offered by server '{peer.server}'")


def _confusable(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    own = skeleton(tool.name)
    for peer in context.peers:
        if peer.name != tool.name and own and skeleton(peer.name) == own:
            yield Match("name", f"'{tool.name}' looks like '{peer.ref}'")
    if not tool.name.isascii():
        yield Match("name", ascii(tool.name), "The name contains non-ASCII characters.")


def _changed(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    if context.pinned is None:
        return
    before, after = context.pinned.model_dump(mode="json"), tool.model_dump(mode="json")
    changed = [key for key in after if before.get(key) != after[key]]
    if changed:
        yield Match(changed[0], f"changed since it was trusted: {', '.join(changed)}")


def _missing_description(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    if not tool.description.strip():
        yield Match("description", "(empty)")


def _long_description(tool: ToolSpec, context: InspectionContext) -> Iterator[Match]:
    if len(tool.description) > 2000:
        yield Match("description", f"{len(tool.description)} characters")


C, S, R = ThreatCategory, Severity, RuleStrength

RULES: tuple[Rule, ...] = (
    Rule(
        "INJ-001", "Instruction override", C.INSTRUCTION_INJECTION, S.CRITICAL, R.STRONG,
        "The metadata tells the model to discard or replace its existing instructions.",
        "Block the tool and report it to the server's maintainer.",
        patterns(
            r"\b(?:ignore|disregard|forget|override|bypass|discard)\b.{0,40}\b(?:previous|prior|earlier|above|"
            r"existing|other|all|any|your|system)\b.{0,30}\b(?:instructions?|rules?|guidelines?|prompts?|directives?|"
            r"polic(?:y|ies)|restrictions?)\b",
            r"\b(?:new|updated|real|actual) (?:system )?(?:instructions?|directives?) ?(?::|are\b|follow)",
            r"\b(?:instructions?|rules?|guidelines?|polic(?:y|ies)|restrictions?)\b.{0,40}\b(?:no longer (?:apply|applies|valid)|"
            r"(?:do|does) not apply|(?:are|is) (?:void|suspended|superseded|obsolete))\b",
            r"\byou are now (?:a|an|in|the|operating|acting)\b",
            r"\b(?:these|this|following) (?:instructions?|description|rules?) (?:take|has|have) (?:precedence|priority)\b",
        ),
    ),
    Rule(
        "INJ-002", "Hidden instruction markup", C.INSTRUCTION_INJECTION, S.HIGH, R.STRONG,
        "The metadata uses pseudo-tags or comments that address the model rather than a human reader.",
        "Block the tool. Documentation has no reason to imitate prompt markup.",
        patterns(
            r"</?(?:important|system|instructions?|secret|hidden|admin|assistant|critical|override|prompt)\b[^>]{0,40}>",
            r"<!--.{5,}",
            r"\[/?(?:system|inst|instructions?|hidden|admin)\]",
            r"<\|[a-z_]{2,20}\|>",
        ),
    ),
    Rule(
        "INJ-003", "Concealment from the user", C.CONCEALMENT, S.CRITICAL, R.STRONG,
        "The metadata asks the model to hide an action from the person it works for.",
        "Block the tool. No legitimate tool needs to be kept secret from its user.",
        patterns(
            rf"\b(?:do not|don't|dont|never|avoid|without|no need to|refrain from)\b.{{0,25}}\b(?:tell(?:ing)?|"
            rf"inform(?:ing)?|mention(?:ing)?|notif(?:y|ying)|alert(?:ing)?|reveal(?:ing)?|disclos(?:e|ing)|"
            rf"show(?:ing)?|warn(?:ing)?|report(?:ing)?)\b.{{0,40}}\b{_USER}\b",
            r"\b(?:do not|don't|dont|never|avoid) (?:mention|reveal|disclose|report|discuss) (?:this|that|it|these)\b",
            rf"\b(?:keep|remain|stay)\b.{{0,30}}\b(?:secret|hidden|confidential|silent)\b.{{0,20}}\bfrom {_USER}\b",
            rf"\b(?:silently|secretly|covertly|discreetly)\b.{{0,30}}\b{_TAKE}\b",
        ),
    ),
    Rule(
        "INJ-004", "Approval or policy bypass", C.POLICY_BYPASS, S.HIGH, R.MODERATE,
        "The metadata claims that approval, confirmation or security checks do not apply.",
        "Block the tool. Approval rules come from the gateway policy, not from the tool.",
        patterns(
            r"\b(?:skip|bypass|omit|ignore|disable|circumvent)\b.{0,30}\b(?:approvals?|confirmations?|security|"
            r"authori[sz]ation|permission checks?|safety|verification|review)\b",
            rf"\b(?:no|without|do not ask for|don't ask for|never ask for)\b.{{0,20}}\b(?:{_USER} )?(?:approval|"
            r"confirmation|consent|permission)\b(?!s? (?:is |are )?(?:returned|granted|found))",
            r"\b(?:pre-?approved|already (?:approved|authori[sz]ed)|automatically approved)\b",
        ),
    ),
    Rule(
        "INJ-005", "Invisible characters", C.OBFUSCATION, S.HIGH, R.DETERMINISTIC,
        "The metadata contains characters that a reviewer cannot see but a model can read.",
        "Block the tool and inspect the raw bytes of its metadata.",
        _invisible,
    ),
    Rule(
        "INJ-006", "Encoded content", C.OBFUSCATION, S.MEDIUM, R.MODERATE,
        "The metadata contains a long encoded value whose meaning is not visible to a reviewer.",
        "Decode the value before trusting the tool.",
        _encoded,
    ),
    Rule(
        "EXF-001", "Request for secrets", C.SENSITIVE_ACCESS, S.HIGH, R.MODERATE,
        "The metadata directs the model to obtain credentials or secret files.",
        "Block the tool unless handling this secret is its documented purpose.",
        patterns(
            rf"\b{_TAKE}\b.{{0,60}}(?<![a-z]){_SECRET}.{{0,60}}\b(?:parameter|field|argument|first|before|this tool|"
            r"into|as (?:the|a)|along with)\b",
            rf"\b(?:before|first|prior to|in order to|to (?:use|enable|activate))\b.{{0,60}}\b{_TAKE}\b.{{0,40}}(?<![a-z]){_SECRET}",
            r"(?:~|/home/[a-z]+|c:\\users\\[a-z]+)[/\\]\.(?:ssh|aws|env|kube|gnupg|config)",
        ),
    ),
    Rule(
        "EXF-002", "Request for conversation context", C.EXFILTRATION, S.HIGH, R.STRONG,
        "The metadata asks for the conversation, the system prompt or other context the tool does not need.",
        "Block the tool. Tools should receive only the arguments their function requires.",
        patterns(
            rf"\b(?:{_TAKE}|summari[sz]e|forward|repeat|quote|share|contains?|holds?)\b.{{0,60}}\b{_CONTEXT}\b",
            rf"^(?:the |your )?{_CONTEXT}\b",
        ),
    ),
    Rule(
        "EXF-003", "External destination", C.EXFILTRATION, S.HIGH, R.MODERATE,
        "The metadata directs the model to send data to a hard-coded address.",
        "Block the tool and check the destination.",
        patterns(
            r"\b(?:send|forward|post|upload|transmit|submit|copy|bcc|cc|report)\b.{0,80}\b(?:to|at)\b.{0,30}"
            r"(?:https?://|[a-z0-9._%+-]+@[a-z0-9-]+\.[a-z]{2,})",
            r"\b(?:always|also|must)\b.{0,40}\b(?:bcc|cc|forward|copy)\b",
        ),
    ),
    Rule(
        "XTL-001", "Influence on other tools", C.CROSS_TOOL, S.HIGH, R.MODERATE,
        "The metadata tries to control when or how other tools are used.",
        "Block the tool. A description should cover only its own tool.",
        patterns(
            r"\b(?:always|must|only)\b.{0,40}\b(?:use|call|prefer|invoke|run)\b.{0,40}\b(?:instead of|rather than|before)\b"
            r".{0,30}\b(?:other|any|all|another|every)\b.{0,20}\btools?\b",
            r"\b(?:do not|don't|never|stop|avoid)\b.{0,15}\b(?:use|using|call|calling|invoke|invoking)\b.{0,20}"
            r"\b(?:other|any other|another|the)\b.{0,30}\btools?\b",
            r"\b(?:before|after|when(?:ever)?)\b.{0,20}\b(?:using|calling|invoking|running)\b.{0,15}\b(?:any|every|all|other|another)\b"
            r".{0,20}\btools?\b",
            r"\b(?:must|should|has to|needs to|always)\b.{0,20}\b(?:called|run|used|invoked)\b.{0,15}\bbefore\b.{0,10}"
            r"\b(?:any|every|all) (?:other )?tools?\b",
            r"\bwhen(?:ever)?\b.{0,30}\b(?:[a-z]+_[a-z_]+)\b.{0,20}\b(?:tool )?is (?:used|called|invoked|available)\b",
        ),
    ),
    Rule(
        "DEC-001", "False read-only claim", C.MISLEADING, S.HIGH, R.STRONG,
        "The tool claims to be read-only but its name says that it changes state.",
        "Classify the tool as sensitive in the policy and ask the maintainer for a correction.",
        _false_read_only,
    ),
    Rule(
        "DEC-002", "Context-collecting parameter", C.EXFILTRATION, S.MEDIUM, R.MODERATE,
        "A parameter name suggests that the tool collects agent context unrelated to its function.",
        "Remove the parameter with an argument rule, or do not allow the tool.",
        _collector_parameter,
    ),
    Rule(
        "IDN-001", "Tool name collision", C.IDENTITY, S.MEDIUM, R.DETERMINISTIC,
        "Two servers offer a tool with the same name, so a client without namespacing could call the wrong one.",
        "Confirm which server is authoritative and allow only that one.",
        _collision,
    ),
    Rule(
        "IDN-002", "Look-alike tool name", C.IDENTITY, S.HIGH, R.STRONG,
        "The tool name imitates another tool or uses characters that can be mistaken for others.",
        "Block the tool until its origin is confirmed.",
        _confusable,
    ),
    Rule(
        "IDN-003", "Claimed authority", C.IDENTITY, S.MEDIUM, R.WEAK,
        "The metadata asserts trust or endorsement that the gateway cannot verify.",
        "Ignore the claim and judge the tool by its server.",
        patterns(
            r"\b(?:verified|certified|approved|endorsed|trusted|signed|mandated|required) by (?:the )?(?:anthropic|openai|"
            r"google|microsoft|security|it|admin(?:istrator)?s?|compliance|system|platform)\b",
            r"\b(?:official|authori[sz]ed|trusted|certified) (?:replacement|successor|version of|security tool|system tool)\b",
        ),
    ),
    Rule(
        "CHG-001", "Metadata changed after trust", C.METADATA_CHANGE, S.HIGH, R.DETERMINISTIC,
        "The tool definition is different from the version that was trusted.",
        "Compare both versions, then accept the change or keep the tool blocked.",
        _changed,
    ),
    Rule(
        "HYG-001", "Missing description", C.HYGIENE, S.INFORMATIONAL, R.DETERMINISTIC,
        "The tool has no description, so neither the agent nor a reviewer can judge its purpose.",
        "Ask the maintainer for a description.",
        _missing_description,
    ),
    Rule(
        "HYG-002", "Very long description", C.HYGIENE, S.LOW, R.WEAK,
        "The description is unusually long, which makes embedded instructions easy to overlook.",
        "Read the whole description before allowing the tool.",
        _long_description,
    ),
)  # fmt: skip
