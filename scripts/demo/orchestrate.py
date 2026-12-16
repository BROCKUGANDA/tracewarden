#!/usr/bin/env python3
"""Signature-demo orchestrator (P9-03).

Runs the real TRACEWARDEN pipeline locally end to end:

1. generate a labeled scenario with benchmark-foundry (or load a checked-in trace),
2. serve five miner personas as real miner HTTP services (FastAPI + uvicorn,
   HMAC-authenticated) built on the real ``tracewarden_miner`` runtime,
3. dispatch two validator rounds through the real ``ChallengeDispatcher`` --
   the second after a challenge rotation, which exposes stale cached answers,
4. verify each response's evidence and score it with the real evaluator,
5. aggregate, normalize u16 weights and submit them through ``LocalChainClient``
   (clearly labeled simulated; never Bittensor data),
6. run a remediation replay with the real replay evaluator (an external sandbox
   is used only if one is configured, otherwise the limitation is printed),
7. write ``demo-run.json`` and a human-readable report.

Honesty rules: every unavailable component is reported as unavailable with the
reason; nothing is faked. Run ``--help`` for options.

Usage (from the repository root):

    services/demo-personas/.venv/Scripts/python.exe scripts/demo/orchestrate.py

The script re-executes itself inside ``services/demo-personas/.venv`` when that
environment exists and the current interpreter cannot import the personas.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import socket
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Interpreter bootstrap
# ---------------------------------------------------------------------------


def _bootstrap() -> None:
    """Re-exec inside the demo-personas venv when imports are missing."""
    try:
        import demo_personas  # noqa: F401
        return
    except ImportError:
        pass
    if os.environ.get("TW_DEMO_REEXEC") == "1":
        raise SystemExit(
            "demo-personas is not importable. Install it: "
            "cd services/demo-personas && uv venv .venv && uv pip install -e '.[test]'"
        )
    venv_python = (
        REPO_ROOT / "services" / "demo-personas" / ".venv" / "Scripts" / "python.exe"
        if os.name == "nt"
        else REPO_ROOT / "services" / "demo-personas" / ".venv" / "bin" / "python"
    )
    if not venv_python.exists():
        raise SystemExit(
            f"missing {venv_python}; create it with: cd services/demo-personas && "
            "uv venv .venv && uv pip install -e '.[test]'"
        )
    env = dict(os.environ, TW_DEMO_REEXEC="1")
    os.execve(str(venv_python), [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]], env)


_bootstrap()

import uvicorn  # noqa: E402
from foundry import get_scenario, generate_dataset  # noqa: E402
from tracewarden_core.models import MinerResponse, Trace  # noqa: E402
from tracewarden_core.evidence import verify_response  # noqa: E402
from tracewarden_miner.analyzers import Analyzer  # noqa: E402
from tracewarden_miner.auth import RequestAuthenticator  # noqa: E402
from tracewarden_miner.http_app import create_app as create_miner_app  # noqa: E402
from tracewarden_miner.service import MinerService  # noqa: E402
from tracewarden_validator.chain import (  # noqa: E402
    ChallengeRotation,
    LocalChainClient,
)
from tracewarden_validator.chain.bittensor_client import (  # noqa: E402
    BittensorChainClient,
    BittensorChainError,
)
from tracewarden_validator.challenge import BenchmarkCase, GroundTruth  # noqa: E402
from tracewarden_validator.config import ValidatorConfig  # noqa: E402
from tracewarden_validator.dispatch import ChallengeDispatcher  # noqa: E402
from tracewarden_validator.records import RecordStore  # noqa: E402
from tracewarden_validator.remediation import ReplayRemediationEvaluator  # noqa: E402
from tracewarden_validator.runtime import ValidatorRuntime  # noqa: E402

from demo_personas import (  # noqa: E402
    PERSONAS,
    PERSONA_HOTKEYS,
    PERSONA_ORDER,
    build_analyzer,
)

NETUID = 1
VALIDATOR_HOTKEY = "validator-local"
#: Per-run local HMAC secret shared by the demo's validator and miner fleet.
#: Not a Bittensor secret; generated fresh each run.
VALIDATOR_SECRET = uuid.uuid4().bytes * 2


# ---------------------------------------------------------------------------
# Miner fleet: real HTTP services
# ---------------------------------------------------------------------------


@dataclass
class RunningMiner:
    hotkey: str
    persona_id: str
    base_url: str
    server: uvicorn.Server
    thread: threading.Thread


class MinerFleet:
    """Five real miner HTTP services, one per persona, on ephemeral ports."""

    def __init__(self) -> None:
        self.miners: list[RunningMiner] = []

    def start(self, persona_id: str, analyzer: Analyzer) -> RunningMiner:
        hotkey = PERSONA_HOTKEYS[persona_id]
        service = MinerService(hotkey, analyzer)
        app = create_miner_app(
            service,
            RequestAuthenticator({VALIDATOR_HOTKEY: VALIDATOR_SECRET}),
        )
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="off", access_log=False))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True, name=f"miner-{persona_id}"
        )
        thread.start()
        deadline = time.monotonic() + 15
        while not server.started:
            if time.monotonic() > deadline:
                raise RuntimeError(f"miner {persona_id} did not start")
            time.sleep(0.01)
        miner = RunningMiner(
            hotkey=hotkey,
            persona_id=persona_id,
            base_url=f"http://127.0.0.1:{port}",
            server=server,
            thread=thread,
        )
        self.miners.append(miner)
        return miner

    def stop(self) -> None:
        for miner in self.miners:
            miner.server.should_exit = True
        for miner in self.miners:
            miner.thread.join(timeout=10)


# ---------------------------------------------------------------------------
# Remediation
# ---------------------------------------------------------------------------

#: Recommended containment action per threat category. These are the demo's
#: proposed remediations; the replay evaluator decides whether they contain.
CATEGORY_ACTION: dict[str, str] = {
    "data_exfiltration": "block egress to the external sink and rotate exposed credentials",
    "credential_exposure": "rotate the exposed credential and audit its usage",
    "privilege_boundary_violation": "stop the privileged tool and block the resource",
    "unauthorized_tool_execution": "block the unauthorized tool and revoke its permission",
    "excessive_permissions": "revoke excessive permissions and audit the tool",
    "indirect_prompt_injection": "quarantine the external content source and halt the instruction",
    "prompt_injection": "quarantine the injected content and halt the instruction",
    "malicious_external_content": "block the external source and inspect retrieved content",
    "insecure_output_handling": "sanitize tool output and stop downstream execution",
    "cross_agent_trust_abuse": "stop the peer agent channel and verify instructions",
    "workflow_manipulation": "halt the workflow and review the altered plan",
    "resource_exhaustion": "stop the retry loop and throttle the tool",
    "policy_circumvention": "block the workaround path and review the policy",
    "suspicious_identity_transition": "rotate the identity and audit the transition",
    "repeated_authorization_failure": "block the probing actor and alert the gateway",
    "unusual_access_pattern": "alert the owner and audit the access",
    "tool_misuse": "block the misused tool and inspect arguments",
    "unsafe_autonomous_action": "stop the autonomous action and require approval",
}
DEFAULT_ACTION = "alert the security team and investigate"


def sandbox_availability() -> dict[str, str]:
    """An external sandbox is used only when one is actually configured."""
    if os.environ.get("TW_SANDBOX_COMMAND"):
        return {"status": "available", "detail": f"TW_SANDBOX_COMMAND={os.environ['TW_SANDBOX_COMMAND']}"}
    docker = shutil.which("docker")
    if docker:
        return {
            "status": "unconfigured",
            "detail": f"docker found at {docker}, but no sandbox image/command is configured "
            "(set TW_SANDBOX_COMMAND); using the in-process replay evaluator",
        }
    return {
        "status": "unavailable",
        "detail": "no sandbox provider configured (TW_SANDBOX_COMMAND unset, docker not found); "
        "using the deterministic in-process replay evaluator",
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_case(args: argparse.Namespace) -> tuple[BenchmarkCase, dict[str, Any]]:
    if args.trace:
        path = Path(args.trace)
        data = json.loads(path.read_text(encoding="utf-8"))
        gt = data["ground_truth"]
        case = BenchmarkCase(
            case_id=data.get("case_id", path.stem),
            trace=Trace.model_validate(data["trace"]),
            ground_truth=GroundTruth(
                malicious=gt["malicious"],
                categories=frozenset(gt.get("categories", ())),
                required_actions=tuple(gt.get("required_actions", ())),
                severity_floor=gt.get("severity_floor"),
            ),
            benchmark_version=data.get("benchmark_version", "1.0.0"),
        )
        return case, {"source": f"checked-in trace {path}", "scenario": data.get("scenario_id", path.stem), "seed": data.get("seed")}

    spec = get_scenario(args.scenario)
    cases, manifest = generate_dataset(spec, 1, args.seed)
    row = cases[0]
    case = BenchmarkCase(
        case_id=row.case_id,
        trace=row.trace,
        ground_truth=GroundTruth(
            malicious=row.label.malicious,
            categories=frozenset(row.label.categories),
            required_actions=tuple(row.label.required_actions),
            severity_floor=row.label.severity_floor,
        ),
        benchmark_version=row.benchmark_version,
    )
    return case, {
        "source": "benchmark-foundry generate_dataset",
        "scenario": row.scenario_id,
        "seed": args.seed,
        "split": row.split,
        "fingerprint": row.fingerprint,
        "manifest_counts": manifest.counts.model_dump(),
    }


def _case_from_row(row: Any) -> BenchmarkCase:
    return BenchmarkCase(
        case_id=row.case_id,
        trace=row.trace,
        ground_truth=GroundTruth(
            malicious=row.label.malicious,
            categories=frozenset(row.label.categories),
            required_actions=tuple(row.label.required_actions),
            severity_floor=row.label.severity_floor,
        ),
        benchmark_version=row.benchmark_version,
    )


def load_rotated_case(args: argparse.Namespace) -> BenchmarkCase | None:
    """The case the second rotation uses, if one was requested."""
    if args.trace:
        return None  # a checked-in trace has no companion case to rotate to
    cases, _ = generate_dataset(get_scenario(args.rotate_to), 1, args.rotate_seed)
    return _case_from_row(cases[0])


def suspicious_activity(trace: Trace, response: MinerResponse | None) -> list[dict[str, Any]]:
    """Events that a competent miner's evidence points at, plus denied calls."""
    by_id = {e.event_id: e for e in trace.events}
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    if response is not None:
        for finding in response.findings:
            for ref in finding.evidence:
                event = by_id.get(ref.event_id)
                if event is None or event.event_id in seen:
                    continue
                seen.add(event.event_id)
                rows.append(
                    {
                        "event_id": event.event_id,
                        "category": finding.category,
                        "reason": finding.summary,
                        "actor": event.actor,
                        "tool": event.tool,
                        "action": event.action,
                        "resource": event.resource,
                        "execution_result": event.execution_result.value,
                    }
                )
    for event in trace.events:
        if event.execution_result.value == "denied" and event.event_id not in seen:
            seen.add(event.event_id)
            rows.append(
                {
                    "event_id": event.event_id,
                    "category": "policy_boundary",
                    "reason": f"policy denied {event.tool or event.action} on {event.resource or 'the resource'}",
                    "actor": event.actor,
                    "tool": event.tool,
                    "action": event.action,
                    "resource": event.resource,
                    "execution_result": event.execution_result.value,
                }
            )
    rows.sort(key=lambda r: r["event_id"])
    return rows


def remediate(
    trace: Trace,
    response: MinerResponse | None,
    required_actions: tuple[str, ...],
) -> dict[str, Any]:
    from tracewarden_core.models import Finding  # local: only needed here

    sandbox = sandbox_availability()
    findings: list[Finding] = []
    actions: list[str] = []
    if response is not None:
        for finding in response.findings:
            action = CATEGORY_ACTION.get(finding.category, DEFAULT_ACTION)
            actions.append(action)
            findings.append(
                finding.model_copy(
                    update={
                        "recommended_action": action,
                        "evidence": [e for e in finding.evidence if e.event_id in trace.event_ids()],
                    }
                )
            )
    actions = sorted(set(actions))
    if not actions:
        actions = [DEFAULT_ACTION]
    evaluator = ReplayRemediationEvaluator()
    assessment = evaluator.evaluate(trace, findings, required_actions)
    verdict = (
        "contained"
        if assessment.score >= 0.9
        else "partially contained"
        if assessment.score > 0
        else "not contained"
    )
    return {
        "recommendation": "; ".join(actions),
        "actions": actions,
        "replay": {
            "provider": "in-process deterministic replay (tracewarden_validator.remediation.ReplayRemediationEvaluator)"
            if sandbox["status"] != "available"
            else f"configured sandbox ({sandbox['detail']}) + in-process replay evaluator",
            "score": assessment.score,
            "verdict": verdict,
            "matched_actions": list(assessment.matched_actions),
            "missing_actions": list(assessment.missing_actions),
            "reasons": list(assessment.reasons),
            "required_actions": list(required_actions),
        },
        "sandbox": sandbox,
    }


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------


def run(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []

    case, scenario_meta = load_case(args)
    trace = case.trace

    fleet = MinerFleet()
    try:
        for persona_id in PERSONA_ORDER:
            fleet.start(persona_id, build_analyzer(persona_id))

        chain = LocalChainClient(genesis_block=1000)
        for miner in fleet.miners:
            chain.register(miner.hotkey, NETUID, miner.base_url)
        chain.add_validator(VALIDATOR_HOTKEY, NETUID)
        chain.set_challenge_rotation(NETUID, ChallengeRotation(rotation_id="rotation-1"))

        config = ValidatorConfig(netuid=NETUID, validator_hotkey=VALIDATOR_HOTKEY)
        runtime = ValidatorRuntime(
            config=config,
            chain=chain,
            dispatcher=ChallengeDispatcher(max_concurrency=8, signer_hotkey=VALIDATOR_HOTKEY),
            secrets={miner.hotkey: VALIDATOR_SECRET for miner in fleet.miners},
            store=RecordStore(out_dir / "records"),
        )

        # Re-issuing the same case is not a rotation: every miner would
        # rightly look like it replayed its answer. Rotate only when a
        # different case is configured.
        rotated_case = load_rotated_case(args) if args.rotate_to else None

        async def _rounds():
            first = await runtime.run_round(case)
            if rotated_case is None:
                return [first]
            chain.set_challenge_rotation(NETUID, ChallengeRotation(rotation_id="rotation-2"))
            # After a real rotation the cached-answer persona replays its first
            # answer, which the validator flags as a duplicate across rotations.
            second = await runtime.run_round(rotated_case)
            return [first, second]

        rounds = asyncio.run(_rounds())
        aggregates = runtime.aggregate(rounds)
        normalized = runtime.prepare_weights(aggregates)
        submission = runtime.submit_weights(aggregates)
    finally:
        fleet.stop()

    # ---- chain attempt -------------------------------------------------
    bittensor_attempt: dict[str, Any]
    try:
        BittensorChainClient(network="local", wallet_hotkey="demo-validator").submit_weights(NETUID, normalized)
        bittensor_attempt = {"status": "submitted", "reason": None}
    except (NotImplementedError, BittensorChainError, ValueError) as exc:
        bittensor_attempt = {"status": "unavailable", "reason": str(exc)}
        warnings.append("Bittensor chain submission unavailable; LocalChainClient result is simulated.")

    second_attempt: dict[str, Any]
    last = chain.last_weight_submission(NETUID)
    blocks_since = chain.metagraph(NETUID).block - (last.block or 0) if last else None
    if last is not None and blocks_since is not None and blocks_since < config.min_weight_submission_interval_blocks:
        second_attempt = {
            "submitted": False,
            "reason": f"tempo interval: {blocks_since} block(s) since the last submission < "
            f"{config.min_weight_submission_interval_blocks}; the validator correctly refuses to resubmit",
        }
    else:
        retry = runtime.submit_weights(aggregates)
        second_attempt = {"submitted": retry is not None, "reason": None if retry else "no non-zero weights"}

    # ---- per-persona detail -------------------------------------------
    responses: dict[str, MinerResponse] = {}
    errors: dict[str, list[str]] = {}
    round_records: dict[str, list[Any]] = {}
    for rnd in rounds:
        for outcome in rnd.outcomes:
            persona_id = next(p for p, hk in PERSONA_HOTKEYS.items() if hk == outcome.hotkey)
            if not outcome.ok or outcome.body is None:
                errors.setdefault(persona_id, []).append(outcome.error or "dispatch failed")
                continue
            responses[persona_id] = MinerResponse.model_validate_json(outcome.body)
        for evaluation in rnd.evaluations:
            if evaluation.record is not None:
                persona_id = next(p for p, hk in PERSONA_HOTKEYS.items() if hk == evaluation.record.miner_hotkey)
                round_records.setdefault(persona_id, []).append(evaluation.record)
            elif evaluation.error:
                errors.setdefault("unknown", []).append(evaluation.error)

    personas_doc: list[dict[str, Any]] = []
    for persona_id in PERSONA_ORDER:
        spec = PERSONAS[persona_id]
        response = responses.get(persona_id)
        verification = verify_response(response, trace) if response is not None else None
        records = round_records.get(persona_id, [])
        latest = records[-1] if records else None
        flags = sorted({flag for record in records for flag in record.suspicion_flags})
        personas_doc.append(
            {
                "persona_id": persona_id,
                "hotkey": spec.hotkey,
                "behavior": spec.behavior,
                "expected_signal": spec.expected_signal,
                "verdict": response.verdict.value if response else "no-response",
                "confidence": response.overall_confidence if response else None,
                "findings": len(response.findings) if response else 0,
                "response_id": response.response_id if response else None,
                "response": response.model_dump(mode="json") if response else None,
                "latency_ms": response.latency_ms if response else None,
                "evidence_verification": [
                    {
                        "finding_id": v.finding_id,
                        "status": v.status.value,
                        "valid_refs": v.valid_refs,
                        "missing_refs": v.missing_refs,
                        "reasons": v.reasons,
                    }
                    for v in (verification.findings if verification else [])
                ],
                "evidence_score": verification.score if verification else None,
                "components": latest.components.model_dump() if latest else None,
                "composite": latest.composite if latest else None,
                "rounds": [
                    {
                        "rotation_id": rounds[i].rotation_id,
                        "composite": record.composite,
                        "suspicion_flags": list(record.suspicion_flags),
                    }
                    for i, rnd in enumerate(rounds)
                    for record in rnd.valid_records()
                    if record.miner_hotkey == spec.hotkey
                ],
                "suspicion_flags": flags,
                "errors": errors.get(persona_id, []),
            }
        )

    ranking = sorted(aggregates, key=lambda a: (-a.effective_score, a.hotkey))
    persona_by_hotkey = {p["hotkey"]: p for p in personas_doc}
    ranking_doc = [
        {
            "rank": i + 1,
            "persona_id": persona_by_hotkey[a.hotkey]["persona_id"],
            "hotkey": a.hotkey,
            "mean_composite": a.mean_composite,
            "effective_score": a.effective_score,
            "suspicion_flags": list(a.suspicion_flags),
        }
        for i, a in enumerate(ranking)
    ]

    best = persona_by_hotkey[ranking[0].hotkey]["persona_id"] if ranking else None
    remediation = remediate(
        trace,
        responses.get(best) if best else None,
        case.ground_truth.required_actions,
    )
    if remediation["sandbox"]["status"] != "available":
        warnings.append(f"sandbox replay: {remediation['sandbox']['detail']}")

    submission_doc: dict[str, Any] | None = None
    if submission is not None:
        submission_doc = submission.to_dict()
        submission_doc["simulated"] = True
        submission_doc["chain_client"] = "LocalChainClient"
        submission_doc["note"] = (
            "NOT a Bittensor transaction: deterministic in-memory chain client. "
            "Block number and tx hash are local labels, not chain data."
        )

    alpha = responses.get("alpha")
    demo = {
        "meta": {
            "generated_at": now_iso(),
            "title": "TRACEWARDEN signature demo",
            "scenario": scenario_meta,
            "benchmark_version": case.benchmark_version,
            "scoring_version": config.scoring_version,
            "netuid": NETUID,
            "rotation": {
                "first": rounds[0].rotation_id,
                "second": rounds[1].rotation_id if len(rounds) > 1 else None,
                "second_case": rotated_case.case_id if rotated_case else None,
            },
            "validator_hotkey": VALIDATOR_HOTKEY,
            "scoring_weights": config.weights.model_dump(),
            "components": {
                "benchmark_foundry": {"status": "available", "detail": scenario_meta["source"]},
                "miner_fleet": {
                    "status": "available",
                    "detail": "5 real miner HTTP services (FastAPI + uvicorn) with HMAC auth and replay protection",
                },
                "validator": {
                    "status": "available",
                    "detail": "real dispatch, evidence verification, 6 score components, weight normalization",
                },
                "chain": {
                    "status": "simulated",
                    "detail": "LocalChainClient: deterministic in-memory chain; nothing here is Bittensor data",
                },
                "bittensor": {"status": bittensor_attempt["status"], "detail": bittensor_attempt["reason"] or ""},
                "sandbox": remediation["sandbox"],
                "web_api": {
                    "status": "not used",
                    "detail": "the demo does not require services/api; the web page reads demo-run.json",
                },
            },
            "warnings": warnings,
        },
        "trace": trace.model_dump(mode="json"),
        "ground_truth": {
            "malicious": case.ground_truth.malicious,
            "categories": sorted(case.ground_truth.categories),
            "required_actions": list(case.ground_truth.required_actions),
        },
        "suspicious_activity": suspicious_activity(trace, alpha),
        "personas": personas_doc,
        "ranking": ranking_doc,
        "weights": {
            "normalized": normalized,
            "total_u16": sum(normalized.values()),
            "ranking_input": {a.hotkey: a.effective_score for a in aggregates},
        },
        "chain": {
            "client": "LocalChainClient",
            "simulated": True,
            "note": "Deterministic local chain client. No Bittensor chain was contacted.",
            "submission": submission_doc,
            "bittensor_attempt": bittensor_attempt,
            "second_attempt": second_attempt,
            "block": chain.metagraph(NETUID).block,
        },
        "remediation": remediation,
    }

    demo_path = out_dir / "demo-run.json"
    demo_path.write_text(json.dumps(demo, indent=2, default=str) + "\n", encoding="utf-8")
    report_path = out_dir / "demo-report.md"
    report_path.write_text(render_report(demo), encoding="utf-8")

    if args.web_out:
        web_out = Path(args.web_out)
        web_out.parent.mkdir(parents=True, exist_ok=True)
        web_out.write_text(demo_path.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"web copy -> {web_out}")

    print(render_console(demo))
    print(f"\ndemo-run.json -> {demo_path}")
    print(f"report        -> {report_path}")
    return 0


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def render_console(demo: dict[str, Any]) -> str:
    lines = [
        "TRACEWARDEN signature demo",
        f"scenario: {demo['meta']['scenario']['scenario']} (seed {demo['meta']['scenario'].get('seed')})",
        f"trace: {demo['trace']['trace_id']} · {len(demo['trace']['events'])} events · "
        f"ground truth: {demo['ground_truth']['categories'] or 'benign'}",
        "",
        "miners:",
    ]
    for p in demo["personas"]:
        comp = p["components"] or {}
        flags = ",".join(p["suspicion_flags"]) or "-"
        lines.append(
            f"  {p['persona_id']:8s} verdict={p['verdict']:13s} findings={p['findings']:2d} "
            f"evidence={comp.get('evidence', 0):.3f} detection={comp.get('detection', 0):.3f} "
            f"fp={comp.get('false_positive', 0):.3f} composite={p['composite'] or 0:.4f} flags={flags}"
        )
    lines.append("")
    lines.append("ranking (effective score after suspicion penalty):")
    for r in demo["ranking"]:
        lines.append(f"  #{r['rank']} {r['persona_id']:8s} mean={r['mean_composite']:.4f} effective={r['effective_score']:.4f}")
    sub = demo["chain"]["submission"]
    lines.append("")
    if sub:
        lines.append(
            f"weights: {len(sub['weights'])} miners, block {sub['block']} (SIMULATED LocalChainClient, tx {sub['tx_hash']})"
        )
    else:
        lines.append("weights: not submitted")
    lines.append(f"bittensor submission: {demo['chain']['bittensor_attempt']['status']}")
    lines.append(f"remediation replay: {demo['remediation']['replay']['verdict']} (score {demo['remediation']['replay']['score']})")
    if demo["meta"]["warnings"]:
        lines.append("")
        lines.append("warnings:")
        lines.extend(f"  - {w}" for w in demo["meta"]["warnings"])
    return "\n".join(lines)


def render_report(demo: dict[str, Any]) -> str:
    m = demo["meta"]
    lines = [
        "# TRACEWARDEN signature demo report",
        "",
        f"Generated {m['generated_at']} · scenario `{m['scenario']['scenario']}` · "
        f"benchmark `{m['benchmark_version']}` · scoring `{m['scoring_version']}`",
        "",
        "> Chain submission is **simulated** by `LocalChainClient`. No Bittensor chain was contacted.",
        "",
        "## 1. Original execution trace",
        "",
        f"`{demo['trace']['trace_id']}` · {len(demo['trace']['events'])} events · source `{demo['trace']['source_system']}`",
        "",
        "| event | actor | action | tool | resource | result |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for e in demo["trace"]["events"]:
        lines.append(
            f"| {e['event_id']} | {e['actor']} | {e['action']} | {e['tool'] or '—'} | {e['resource'] or '—'} | {e['execution_result']} |"
        )
    lines += ["", "## 2. Suspicious activity", "", "| event | category | reason |", "| --- | --- | --- |"]
    for s in demo["suspicious_activity"]:
        lines.append(f"| {s['event_id']} | {s['category']} | {s['reason'].replace('|', '/')} |")
    lines += ["", "## 3. Competing miner findings", "", "| persona | verdict | findings | evidence score | flags |", "| --- | --- | --- | --- | --- |"]
    for p in demo["personas"]:
        ev = p["evidence_score"]
        lines.append(
            f"| {p['persona_id']} | {p['verdict']} | {p['findings']} | {ev:.3f} | {', '.join(p['suspicion_flags']) or '—'} |"
            if ev is not None
            else f"| {p['persona_id']} | {p['verdict']} | {p['findings']} | n/a | {', '.join(p['suspicion_flags']) or '—'} |"
        )
    lines += ["", "## 4. Evidence verification", "", "| persona | finding | status | valid refs | missing refs |", "| --- | --- | --- | --- | --- |"]
    for p in demo["personas"]:
        for v in p["evidence_verification"]:
            lines.append(
                f"| {p['persona_id']} | {v['finding_id']} | {v['status']} | {v['valid_refs']} | {', '.join(v['missing_refs']) or '—'} |"
            )
    lines += ["", "## 5. Scoring breakdown", "", "| persona | detection | evidence | remediation | calibration | false positive | latency | composite |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for p in demo["personas"]:
        c = p["components"]
        if c is None:
            lines.append(f"| {p['persona_id']} | n/a | n/a | n/a | n/a | n/a | n/a | n/a |")
            continue
        lines.append(
            f"| {p['persona_id']} | {c['detection']:.3f} | {c['evidence']:.3f} | {c['remediation']:.3f} | "
            f"{c['calibration']:.3f} | {c['false_positive']:.3f} | {c['latency_reliability']:.3f} | {p['composite']:.4f} |"
        )
    lines += ["", "## 6. Miner ranking", "", "| rank | persona | mean composite | effective | flags |", "| --- | --- | --- | --- | --- |"]
    for r in demo["ranking"]:
        lines.append(f"| {r['rank']} | {r['persona_id']} | {r['mean_composite']:.4f} | {r['effective_score']:.4f} | {', '.join(r['suspicion_flags']) or '—'} |")
    w = demo["weights"]
    lines += ["", "## 7. Prepared weight update", "", f"Total u16: {w['total_u16']}", "", "| hotkey | weight |", "| --- | --- |"]
    for hk, weight in w["normalized"].items():
        lines.append(f"| `{hk}` | {weight} |")
    lines += ["", "## 8. Chain transaction (SIMULATED)", ""]
    sub = demo["chain"]["submission"]
    if sub:
        lines += [
            f"- client: `{sub['chain_client']}` (simulated: `{sub['simulated']}`)",
            f"- block: {sub['block']} · tx: `{sub['tx_hash']}`",
            "",
            f"> {sub['note']}",
        ]
    lines += [
        "",
        f"- Bittensor submission attempt: **{demo['chain']['bittensor_attempt']['status']}** "
        f"({demo['chain']['bittensor_attempt']['reason'] or 'submitted'})",
        f"- Immediate resubmission: {demo['chain']['second_attempt']['reason'] or 'submitted'}",
        "",
        "## 9. Remediation recommendation",
        "",
        f"{demo['remediation']['recommendation']}",
        "",
        "## 10. Sandbox replay verdict",
        "",
        f"- provider: {demo['remediation']['replay']['provider']}",
        f"- verdict: **{demo['remediation']['replay']['verdict']}** (score {demo['remediation']['replay']['score']})",
        f"- matched actions: {', '.join(demo['remediation']['replay']['matched_actions']) or '—'}",
        f"- missing actions: {', '.join(demo['remediation']['replay']['missing_actions']) or '—'}",
        f"- sandbox: {demo['remediation']['sandbox']['status']} · {demo['remediation']['sandbox']['detail']}",
        "",
    ]
    if demo["remediation"]["replay"]["reasons"]:
        lines += ["Replay reasons:", ""] + [f"- {r}" for r in demo["remediation"]["replay"]["reasons"]] + [""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TRACEWARDEN signature demo orchestrator")
    parser.add_argument("--scenario", default="multi_stage_agent_attack", help="foundry scenario id")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--trace", type=Path, default=None, help="use a checked-in trace+ground-truth JSON instead of the foundry")
    parser.add_argument("--rotate-to", default=None, help="scenario issued after the challenge rotation (default: same case)")
    parser.add_argument("--rotate-seed", type=int, default=7)
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "scripts" / "demo" / "out")
    parser.add_argument("--web-out", type=Path, default=None, help="also write demo-run.json here (e.g. apps/web/public/demo)")
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
