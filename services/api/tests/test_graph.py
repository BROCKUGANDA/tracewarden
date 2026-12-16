"""Intelligence graph: recorded edges only, tenant isolation."""

from __future__ import annotations

from .conftest import auth, sample_response, sample_trace


def _seed(client, app, tenant):
    agent_resp = client.post(
        "/api/v1/agents",
        headers=auth(tenant),
        json={
            "name": "Graph Agent",
            "slug": "graph-agent",
            "framework": "langgraph",
            "declared_tools": ["read_file"],
        },
    )
    assert agent_resp.status_code == 201, agent_resp.text
    agent = agent_resp.json()

    ingest = client.post(
        "/api/v1/traces",
        json={
            "trace": sample_trace("t-graph"),
            "miner_response": sample_response("r-graph"),
            "agent_id": agent["id"],
        },
        headers=auth(tenant),
    )
    assert ingest.status_code == 201, ingest.text
    trace_record_id = ingest.json()["id"]

    from tracewarden_api.models import MinerResponseRecord

    with app.state.session_factory() as session:
        record_id = (
            session.query(MinerResponseRecord)
            .filter_by(tenant_id=tenant.org.id, response_id="r-graph")
            .one()
            .id
        )
    analysis = client.post(
        "/api/v1/traces/analysis",
        json={"trace_record_id": trace_record_id, "miner_response_id": record_id},
        headers=auth(tenant),
    )
    assert analysis.status_code == 201, analysis.text
    return agent, trace_record_id


def test_graph_agent_kind_includes_recorded_chain(client, app, tenants):
    tenant = tenants["alpha"]
    agent, trace_record_id = _seed(client, app, tenant)

    resp = client.get("/api/v1/graph?kind=agent&depth=2&window_days=365", headers=auth(tenant))
    assert resp.status_code == 200, resp.text
    graph = resp.json()
    kinds = {n["kind"] for n in graph["nodes"]}
    assert {"agent", "trace", "finding"} <= kinds
    assert any(n["id"] == f"agent:{agent['id']}" for n in graph["nodes"])
    assert any(n["id"] == f"trace:{trace_record_id}" for n in graph["nodes"])
    edge_kinds = {e["kind"] for e in graph["edges"]}
    assert "executed" in edge_kinds
    assert "produced" in edge_kinds
    assert all(e["source_kind"] == "recorded" for e in graph["edges"])


def test_graph_tenant_isolation(client, app, tenants):
    alpha, beta = tenants["alpha"], tenants["beta"]
    agent, _trace_record_id = _seed(client, app, alpha)

    resp = client.get("/api/v1/graph?kind=agent&depth=2&window_days=365", headers=auth(beta))
    assert resp.status_code == 200, resp.text
    ids = {n["id"] for n in resp.json()["nodes"]}
    assert f"agent:{agent['id']}" not in ids
    assert all(not node_id.startswith("agent:") for node_id in ids)


def test_graph_depth_one_limits_expansion(client, app, tenants):
    tenant = tenants["alpha"]
    _seed(client, app, tenant)
    resp = client.get("/api/v1/graph?kind=agent&depth=1&window_days=365", headers=auth(tenant))
    assert resp.status_code == 200, resp.text
    kinds = {n["kind"] for n in resp.json()["nodes"]}
    # Depth 1 from agents reaches traces but not findings beyond them.
    assert "finding" not in kinds
