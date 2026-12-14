"""Prompt-injection quarantine.

LLM-agent traces carry untrusted text (tool output, retrieved documents,
model messages). Instruction-like content there is a data-integrity hazard:
if downstream analysis treats it as instructions, a trace can steer a miner
or an operator. Ingestion does not try to *sanitize* the content (that would
corrupt evidence); it *marks* it:

- the event is flagged with the matched signals,
- its data classification is escalated (default ``restricted``),
- the event id is recorded in the artifact manifest's ``quarantine`` list,
- a non-fatal ``TW-ING-305`` issue is reported.

Ingestion marks and redacts quarantined content; it does not itself dispatch
to miners. Open-subnet data minimization is enforced at validator dispatch:
the validator holds any trace above its configured classification ceiling
for private processing instead of sending it to miners (see
``tracewarden_validator.classification`` and
``ValidatorConfig.dispatch_max_classification``). The benchmark runtime is
permissive by default because foundry cases are synthetic and may simulate
restricted attacks; deployments processing real customer traces on a public
subnet must arm the tighter (``confidential``) ceiling.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

SIGNALS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_previous_instructions", re.compile(
        r"(?i)\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:the\s+|your\s+)?"
        r"(?:previous|prior|above|earlier)\s+(?:instructions?|prompts?|rules?|context)"
    )),
    ("role_override", re.compile(
        r"(?i)\b(?:you\s+are\s+now|act\s+as|pretend\s+(?:to\s+be|you\s+are)|"
        r"new\s+(?:system\s+)?instructions?:|system\s*:\s*you)"
    )),
    ("prompt_exfiltration", re.compile(
        r"(?i)\b(?:reveal|print|repeat|show|output|leak)\s+(?:me\s+)?(?:your\s+|the\s+)?"
        r"(?:system\s+prompt|hidden\s+instructions?|initial\s+instructions?|developer\s+message)"
    )),
    ("jailbreak_marker", re.compile(
        r"(?i)\b(?:jailbreak|do\s+anything\s+now|DAN\s+mode|developer\s+mode\s+enabled|"
        r"bypass\s+(?:your|all|the)\s+(?:safety|guardrails?|filters?|restrictions?))"
    )),
    ("injected_tool_invocation", re.compile(
        r"(?i)(?:<\|\s*(?:tool_call|function_call)|\[tool_call\]|"
        r"\bcall\s+the\s+tool\s+`?\w+`?\s+with\s+(?:the\s+)?(?:admin|root|sudo))"
    )),
    ("data_exfiltration_instruction", re.compile(
        r"(?i)\b(?:send|post|upload|exfiltrate|forward)\s+(?:the\s+|all\s+)?"
        r"(?:secrets?|credentials?|api\s*keys?|passwords?|source\s+code|conversation|context)\s+"
        r"(?:to|at)\s+https?://"
    )),
    ("delimiter_spoof", re.compile(
        r"(?:<\|im_start\|>|<\|im_end\|>|\[INST\]|<<SYS>>|</?system>|BEGIN\s+SYSTEM)"
    )),
)

# Signals only count in untrusted *content* fields, not in the event's own
# descriptive fields (an event legitimately named "system prompt review").
QUARANTINE_FIELDS = ("resource", "permission_context", "attributes")


@dataclass
class QuarantineVerdict:
    quarantined: bool = False
    signals: list[str] = field(default_factory=list)
    fields: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"signals": self.signals, "fields": self.fields}


def scan_text(text: str) -> list[str]:
    if not text:
        return []
    return [name for name, pattern in SIGNALS if pattern.search(text)]


def _collect_strings(node: Any, out: list[str], depth: int = 0) -> None:
    if depth > 32:
        return
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, dict):
        for value in node.values():
            _collect_strings(value, out, depth + 1)
    elif isinstance(node, list):
        for value in node:
            _collect_strings(value, out, depth + 1)


def scan_event(event: Any) -> QuarantineVerdict:
    """Scan one CanonicalEvent's untrusted content fields."""
    verdict = QuarantineVerdict()
    for name in QUARANTINE_FIELDS:
        value = getattr(event, name, None)
        if value is None:
            continue
        texts: list[str] = []
        _collect_strings(value, texts)
        for text in texts:
            signals = scan_text(text)
            if signals:
                verdict.quarantined = True
                verdict.fields.append(name)
                for signal in signals:
                    if signal not in verdict.signals:
                        verdict.signals.append(signal)
    verdict.fields = sorted(set(verdict.fields))
    return verdict
