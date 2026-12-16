"""Remediation plans, replays and verifications: CRUD, isolation and roles."""

from __future__ import annotations

from .conftest import auth


def _create_incident(client, tenant, title: str = "Suspicious upload") -> dict:
    response = client.post(
        "/api/v1/incidents", json={"title": title, "severity": "high"}, headers=auth(tenant)
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_remediation_plan_create_list_and_tenant_isolation(client, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    incident = _create_incident(client, alpha)

    created = client.post(
        "/api/v1/remediation/plans",
        json={
            "title": "Rotate exposed key",
            "incident_id": incident["id"],
            "status": "approved",
            "priority": 1,
            "steps": ["revoke", "rotate", "verify"],
            "detail": {"source": "incident", "risk": "critical"},
        },
        headers=auth(alpha),
    )
    assert created.status_code == 201, created.text
    plan = created.json()
    assert plan["incident_id"] == incident["id"]
    assert plan["status"] == "approved"
    assert plan["detail"] == {"source": "incident", "risk": "critical"}

    listing = client.get("/api/v1/remediation/plans", headers=auth(alpha)).json()
    assert [item["id"] for item in listing] == [plan["id"]]
    filtered = client.get(
        "/api/v1/remediation/plans", params={"status": "approved"}, headers=auth(alpha)
    ).json()
    assert len(filtered) == 1

    # Beta sees nothing and cannot reference Alpha's incident.
    assert client.get("/api/v1/remediation/plans", headers=auth(beta)).json() == []
    foreign = client.post(
        "/api/v1/remediation/plans",
        json={"title": "Foreign", "incident_id": incident["id"]},
        headers=auth(beta),
    )
    assert foreign.status_code == 404
    assert foreign.json()["code"] == "incident-not-found"


def test_replay_and_verification_records(client, app, tenants):
    from .conftest import sample_response, sample_trace

    alpha, beta = tenants["alpha"], tenants["beta"]
    incident = _create_incident(client, alpha)

    # A finding is required: the replay engine loads its trace and computes
    # the outcome itself (callers can no longer record a status).
    replay_trace = sample_trace("t-replay")
    replay_trace["events"][1]["action"] = "upload_data"
    ingest = client.post(
        "/api/v1/traces",
        json={"trace": replay_trace, "miner_response": sample_response("r-replay")},
        headers=auth(alpha),
    )
    assert ingest.status_code == 201, ingest.text
    from tracewarden_api.models import MinerResponseRecord

    with app.state.session_factory() as session:
        response_record_id = (
            session.query(MinerResponseRecord)
            .filter_by(tenant_id=alpha.org.id, response_id="r-replay")
            .one()
            .id
        )
    analysis = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": ingest.json()["id"], "miner_response_id": response_record_id},
        headers=auth(alpha),
    )
    assert analysis.status_code == 201, analysis.text
    finding = client.get("/api/v1/findings", headers=auth(alpha)).json()["items"][0]

    replay = client.post(
        "/api/v1/remediation/replays",
        json={
            "finding_id": finding["id"],
            "incident_id": incident["id"],
            "actions": [{"kind": "execution_cancellation", "event_ids": ["evt-2"]}],
        },
        headers=auth(alpha),
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["status"] == "passed"
    assert replay.json()["detail"]["metrics"]["unsafe_after"] == 0
    assert replay.json()["detail"]["policy_version"]

    verification = client.post(
        "/api/v1/remediation/verifications",
        json={
            "incident_id": incident["id"],
            "status": "partially_verified",
            "detail": {"evidence_checked": 2, "note": "Intent inferred."},
        },
        headers=auth(alpha),
    )
    assert verification.status_code == 201, verification.text

    assert len(client.get("/api/v1/remediation/replays", headers=auth(alpha)).json()) == 1
    verified = client.get(
        "/api/v1/remediation/verifications",
        params={"status": "partially_verified"},
        headers=auth(alpha),
    ).json()
    assert [item["id"] for item in verified] == [verification.json()["id"]]

    assert client.get("/api/v1/remediation/replays", headers=auth(beta)).json() == []
    assert client.get("/api/v1/remediation/verifications", headers=auth(beta)).json() == []


def test_remediation_status_choices_are_validated(client, tenants):
    alpha = tenants["alpha"]
    for path in ("plans", "replays", "verifications"):
        response = client.post(
            f"/api/v1/remediation/{path}",
            json={"title": "x", "status": "not-a-status"},
            headers=auth(alpha),
        )
        assert response.status_code == 422, (path, response.text)


def test_remediation_finding_reference_must_exist(client, tenants):
    alpha = tenants["alpha"]
    response = client.post(
        "/api/v1/remediation/plans",
        json={"title": "Unknown finding", "finding_id": "does-not-exist"},
        headers=auth(alpha),
    )
    assert response.status_code == 404
    assert response.json()["code"] == "finding-not-found"


def test_remediation_writes_require_admin(client, tenants):
    viewer = tenants["viewer"]
    assert client.get("/api/v1/remediation/plans", headers=auth(viewer)).status_code == 200
    assert client.get("/api/v1/remediation/replays", headers=auth(viewer)).status_code == 200
    assert (
        client.get("/api/v1/remediation/verifications", headers=auth(viewer)).status_code == 200
    )

    for path in ("plans", "replays", "verifications"):
        denied = client.post(
            f"/api/v1/remediation/{path}", json={"title": "nope"}, headers=auth(viewer)
        )
        assert denied.status_code == 403, (path, denied.text)
        assert denied.json()["code"] == "insufficient-role"
