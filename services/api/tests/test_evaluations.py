"""Evaluation history: tenant-scoped, with the miner identity joined."""

from __future__ import annotations

from tracewarden_api.models import EvaluationResult, MinerIdentity
from tests.conftest import Tenant, auth


def _evaluation(app, tenant: Tenant, *, hotkey: str, composite: float) -> None:
    factory = app.state.session_factory
    with factory() as session:
        miner = MinerIdentity(
            tenant_id=tenant.org.id, hotkey=hotkey, display_name="Miner One"
        )
        session.add(miner)
        session.flush()
        session.add(
            EvaluationResult(
                tenant_id=tenant.org.id,
                miner_id=miner.id,
                evidence_score=0.8,
                detection_score=0.7,
                composite=composite,
                details={"source": "test"},
            )
        )
        session.commit()


def test_evaluation_history_joins_miner_identity(client, tenants, app):
    _evaluation(app, tenants["alpha"], hotkey="5Ftest", composite=0.75)

    response = client.get("/api/v1/evaluations", headers=auth(tenants["alpha"]))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    row = body["items"][0]
    assert row["composite"] == 0.75
    assert row["miner_hotkey"] == "5Ftest"
    assert row["miner_display_name"] == "Miner One"


def test_evaluation_history_is_tenant_scoped(client, tenants, app):
    _evaluation(app, tenants["beta"], hotkey="5Fother", composite=0.9)

    response = client.get("/api/v1/evaluations", headers=auth(tenants["alpha"]))
    assert response.status_code == 200
    assert response.json()["total"] == 0
