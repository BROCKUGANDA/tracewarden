"""Notification inbox: emission, unread counts, per-user read receipts."""

from __future__ import annotations

from .conftest import auth, sample_response, sample_trace


def _high_finding(client, app, tenant, *, trace_id="t-notif", response_id="r-notif"):
    ingest = client.post(
        "/api/v1/traces",
        json={"trace": sample_trace(trace_id), "miner_response": sample_response(response_id)},
        headers=auth(tenant),
    )
    assert ingest.status_code == 201, ingest.text
    from tracewarden_api.models import MinerResponseRecord

    with app.state.session_factory() as session:
        record_id = (
            session.query(MinerResponseRecord)
            .filter_by(tenant_id=tenant.org.id, response_id=response_id)
            .one()
            .id
        )
    analysis = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": ingest.json()["id"], "miner_response_id": record_id},
        headers=auth(tenant),
    )
    assert analysis.status_code == 201, analysis.text
    return analysis.json()


def test_high_severity_finding_creates_broadcast_notification(client, app, tenants):
    tenant = tenants["alpha"]
    _high_finding(client, app, tenant)

    listed = client.get("/api/v1/notifications", headers=auth(tenant))
    assert listed.status_code == 200, listed.text
    items = listed.json()
    assert any(i["kind"] == "finding.high_severity" and not i["read"] for i in items)

    count = client.get("/api/v1/notifications/unread-count", headers=auth(tenant)).json()
    assert count["count"] >= 1

    # Beta tenant sees none of alpha's notifications.
    beta_items = client.get("/api/v1/notifications", headers=auth(tenants["beta"])).json()
    assert beta_items == []


def test_incident_creation_notifies_and_read_all_clears(client, tenants):
    tenant = tenants["alpha"]
    created = client.post(
        "/api/v1/incidents",
        json={"title": "Suspicious upload", "severity": "high"},
        headers=auth(tenant),
    )
    assert created.status_code == 201, created.text

    before = client.get("/api/v1/notifications/unread-count", headers=auth(tenant)).json()["count"]
    assert before >= 1

    cleared = client.post("/api/v1/notifications/read-all", headers=auth(tenant))
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["count"] == 0
    after = client.get("/api/v1/notifications/unread-count", headers=auth(tenant)).json()["count"]
    assert after == 0

    items = client.get("/api/v1/notifications", headers=auth(tenant)).json()
    assert all(i["read"] for i in items)


def test_read_single_notification(client, tenants):
    tenant = tenants["alpha"]
    client.post(
        "/api/v1/incidents",
        json={"title": "Read me", "severity": "low"},
        headers=auth(tenant),
    )
    items = client.get("/api/v1/notifications", headers=auth(tenant)).json()
    target = next(i for i in items if i["title"] == "Incident opened: Read me")
    assert target["read"] is False
    read = client.post(f"/api/v1/notifications/{target['id']}/read", headers=auth(tenant))
    assert read.status_code == 200, read.text
    assert read.json()["read"] is True

    missing = client.post("/api/v1/notifications/nope/read", headers=auth(tenant))
    assert missing.status_code == 404
