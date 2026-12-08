#!/usr/bin/env python3
"""Seed a local TRACEWARDEN API for the web Signature Demo page.

Ingests the signature-demo trace together with the best-ranked persona's
MinerResponse over HTTP (the API verifies it with the real LocalCoreBackend),
links the stored response to the stored trace, then runs analysis so grounded
findings land in the database the web app reads.

Run it with services/api's interpreter (it imports the API package):

    cd services/api
    .venv/Scripts/python.exe ../../scripts/web/seed_demo.py --key twk_...

An API key must already exist for the tenant (the API has no signup). Reads
scripts/demo/out/demo-run.json; run scripts/demo/orchestrate.py first.
Idempotent: an already-ingested trace is reused.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_RUN = REPO_ROOT / "scripts" / "demo" / "out" / "demo-run.json"


def request(base: str, method: str, path: str, key: str | None, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            raw = res.read()
            return res.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {"detail": raw.decode(errors="replace")}
        return exc.code, payload


def find_response_id(response_id: str) -> str | None:
    from sqlalchemy import select

    from tracewarden_api.config import Settings
    from tracewarden_api.db import create_db_engine, create_session_factory
    from tracewarden_api.models import MinerResponseRecord

    engine = create_db_engine(Settings())
    try:
        with create_session_factory(engine)() as session:
            record = session.scalar(select(MinerResponseRecord).where(MinerResponseRecord.response_id == response_id))
            return record.id if record is not None else None
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="seed the local API for the Signature Demo page")
    parser.add_argument("--api", default=os.environ.get("NEXT_PUBLIC_TRACEWARDEN_API_URL", "http://localhost:8000"))
    parser.add_argument("--key", default=os.environ.get("TW_API_KEY"), help="existing API key (the API has no signup)")
    parser.add_argument("--demo-run", type=Path, default=DEMO_RUN)
    args = parser.parse_args(argv)

    status, _ = request(args.api, "GET", "/healthz", None)
    if status != 200:
        print(f"API at {args.api} is not healthy (status {status}); start it first", file=sys.stderr)
        return 2
    if not args.key:
        print("no API key: pass --key or TW_API_KEY with an existing credential", file=sys.stderr)
        return 2
    if not args.demo_run.exists():
        print(f"missing {args.demo_run}; run scripts/demo/orchestrate.py first", file=sys.stderr)
        return 2

    demo = json.loads(args.demo_run.read_text(encoding="utf-8"))
    best_id = demo["ranking"][0]["persona_id"] if demo["ranking"] else None
    persona = next((p for p in demo["personas"] if p["persona_id"] == best_id), None)
    miner_response = persona.get("response") if persona else None
    if not miner_response:
        print("the demo run has no stored miner response", file=sys.stderr)
        return 2

    payload: dict = {"trace": demo["trace"], "miner_response": miner_response}
    status, body = request(args.api, "POST", "/api/v1/traces", args.key, payload)
    if status == 201:
        print(f"ingested trace {body['trace_id']} ({body['event_count']} events) with persona {best_id}'s response")
        record_id = body["id"]
    elif status == 409:
        print(f"trace {demo['trace']['trace_id']} already ingested; reusing it")
        status, page = request(args.api, "GET", "/api/v1/traces?limit=50", args.key)
        match = next((t for t in page.get("items", []) if t["trace_id"] == demo["trace"]["trace_id"]), None)
        if match is None:
            print("could not locate the existing trace record", file=sys.stderr)
            return 1
        record_id = match["id"]
    else:
        print(f"trace ingestion failed: {status} {json.dumps(body)[:400]}", file=sys.stderr)
        return 1

    status, page = request(args.api, "GET", f"/api/v1/findings?trace_record_id={record_id}", args.key)
    if status == 200 and page.get("total", 0) > 0:
        print(f"{page['total']} finding(s) already stored for the trace")
        return 0

    try:
        response_db_id = find_response_id(miner_response["response_id"])
    except ImportError:
        print("run this script with services/api's interpreter to look up the stored response", file=sys.stderr)
        return 1
    if response_db_id is None:
        print("stored miner response not found; the trace was ingested without it", file=sys.stderr)
        return 1

    status, task = request(
        args.api,
        "POST",
        "/api/v1/traces/analysis",
        args.key,
        {"trace_record_id": record_id, "miner_response_id": response_db_id},
    )
    if status == 201:
        print(f"analysis {task['status']}: findings stored for trace record {record_id}")
        return 0
    print(f"analysis failed: {status} {json.dumps(task)[:400]}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
