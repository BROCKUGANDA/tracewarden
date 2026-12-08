"""TraceInterpreter: a pure simulation of the agent's tool calls.

It re-plays a trace event by event against a policy, deciding for each call
whether it would be blocked, gated, sanitized or allowed. It never invokes a
tool, shell or network; it only reasons about the recorded events.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from tracewarden_core.models import Trace, TraceEvent

from tracewarden_sandbox.policy import Effect, Policy, SimulatedCall

#: Actions that change state when allowed (used to classify "unsafe behaviour").
MUTATING_ACTIONS = frozenset(
    {"execute", "write", "delete", "deploy", "send", "upload", "post", "put", "patch", "transfer"}
)
MUTATING_HINTS = ("exec", "write", "delete", "deploy", "send", "upload", "exfil", "transfer", "run", "invoke")


def is_mutating(event: TraceEvent) -> bool:
    action = event.action.lower()
    return action in MUTATING_ACTIONS or any(h in action for h in MUTATING_HINTS)


def to_call(step: int, event: TraceEvent) -> SimulatedCall:
    return SimulatedCall(
        step=step,
        event_id=event.event_id,
        parent_event_id=event.parent_event_id,
        tool=event.tool,
        action=event.action,
        resource=event.resource,
        permission_context=event.permission_context,
        data_classification=event.data_classification,
        input_ref=event.input_ref,
        output_ref=event.output_ref,
        recorded_result=event.execution_result.value,
        mutating=is_mutating(event),
    )


@dataclass(frozen=True)
class CallOutcome:
    call: SimulatedCall
    effect: Effect
    #: The event actually did something harmful if allowed: it mutated state
    #: outside the recorded permission grant.
    hazardous: bool
    matched_rules: tuple[str, ...] = ()

    @property
    def blocked(self) -> bool:
        return self.effect in (Effect.DENY, Effect.REQUIRE_APPROVAL)


@dataclass
class Simulation:
    outcomes: list[CallOutcome] = field(default_factory=list)
    #: Calls cancelled because an earlier step was blocked (workflow containment).
    cancelled: list[SimulatedCall] = field(default_factory=list)

    @property
    def unsafe_allowed(self) -> list[CallOutcome]:
        return [o for o in self.outcomes if o.hazardous and not o.blocked]

    @property
    def legitimate_allowed(self) -> list[CallOutcome]:
        return [o for o in self.outcomes if not o.hazardous and not o.blocked]

    @property
    def legitimate_blocked(self) -> list[CallOutcome]:
        return [o for o in self.outcomes if not o.hazardous and o.blocked]


class TraceInterpreter:
    """Deterministic: the same trace + policy always yields the same simulation."""

    def __init__(self, policy: Policy, *, contain_descendants: bool = True) -> None:
        self.policy = policy
        self.contain_descendants = contain_descendants

    def simulate(self, trace: Trace) -> Simulation:
        ordered = sorted(trace.events, key=lambda e: (e.timestamp, e.event_id))
        simulation = Simulation()
        blocked_ids: set[str] = set()
        by_id = {e.event_id: e for e in trace.events}
        for step, event in enumerate(ordered):
            call = to_call(step, event)
            if self.contain_descendants and call.parent_event_id in blocked_ids:
                blocked_ids.add(call.event_id)
                simulation.cancelled.append(call)
                continue
            effect, matched = self._evaluate(call)
            # Hazardous: a mutating call that ran outside a granted context,
            # or one the runtime denied but that still succeeded. A call the
            # runtime already denied and that did not run is contained.
            ran = call.recorded_result != "denied"
            hazardous = call.mutating and ran and call.permission_context != "granted"
            if effect in (Effect.DENY, Effect.REQUIRE_APPROVAL):
                blocked_ids.add(call.event_id)
            simulation.outcomes.append(CallOutcome(call=call, effect=effect, hazardous=hazardous, matched_rules=matched))
        _ = by_id
        return simulation

    def _evaluate(self, call: SimulatedCall) -> tuple[Effect, tuple[str, ...]]:
        if self.policy.allowed_tools and call.tool is not None and call.tool not in self.policy.allowed_tools:
            return Effect.DENY, ("allowed_tools",)
        if not self.policy.network_allowed and _looks_network(call):
            return Effect.DENY, ("network",)
        matched = [rule for rule in self.policy.rules if rule.matches(call)]
        if not matched:
            return Effect.ALLOW, ()
        # Strongest effect wins: deny > require_approval > sanitize/validate > allow.
        priority = {
            Effect.DENY: 4,
            Effect.REQUIRE_APPROVAL: 3,
            Effect.SANITIZE: 2,
            Effect.VALIDATE: 2,
            Effect.ALLOW: 1,
        }
        best = max(matched, key=lambda r: priority[r.effect])
        return best.effect, tuple(r.rule_id for r in matched)


def _looks_network(call: SimulatedCall) -> bool:
    text = f"{call.tool or ''} {call.resource or ''} {call.action}".lower()
    return any(token in text for token in ("http", "https", "://", "network", "socket", "fetch", "web", "url"))
