from __future__ import annotations

from tracewarden_api.models import NotificationPreference
from tracewarden_api.services.email import filter_recipients_by_preference


def _auth(tenant) -> dict[str, str]:
    return {"Authorization": f"Bearer {tenant.api_key}"}


def test_notification_preferences_return_catalog_and_defaults(client, tenants):
    response = client.get(
        "/api/v1/notifications/preferences", headers=_auth(tenants["alpha"])
    )
    assert response.status_code == 200, response.text
    items = {item["event_type"]: item for item in response.json()["items"]}
    assert items["security"]["email_enabled"] is True
    assert items["billing"]["email_enabled"] is True
    assert items["weekly_digest"]["email_enabled"] is True
    assert items["security"]["mandatory"] is True


def test_notification_preferences_persist_and_are_tenant_scoped(
    client, tenants
):
    update = client.put(
        "/api/v1/notifications/preferences/weekly_digest",
        headers=_auth(tenants["alpha"]),
        json={"email_enabled": False},
    )
    assert update.status_code == 200, update.text
    assert update.json()["email_enabled"] is False

    alpha = client.get(
        "/api/v1/notifications/preferences", headers=_auth(tenants["alpha"])
    )
    beta = client.get(
        "/api/v1/notifications/preferences", headers=_auth(tenants["beta"])
    )
    alpha_items = {item["event_type"]: item for item in alpha.json()["items"]}
    beta_items = {item["event_type"]: item for item in beta.json()["items"]}
    assert alpha_items["weekly_digest"]["email_enabled"] is False
    assert beta_items["weekly_digest"]["email_enabled"] is True


def test_mandatory_notification_preferences_cannot_be_disabled(client, tenants):
    response = client.put(
        "/api/v1/notifications/preferences/security",
        headers=_auth(tenants["alpha"]),
        json={"email_enabled": False},
    )
    assert response.status_code == 422


def test_optional_email_preferences_filter_only_the_matching_tenant_user(app, tenants):
    tenant = tenants["alpha"]
    with app.state.session_factory() as session:
        session.add(
            NotificationPreference(
                tenant_id=tenant.org.id,
                user_id=tenant.user.id,
                event_type="account_access",
                email_enabled=False,
            )
        )
        session.commit()
        assert filter_recipients_by_preference(
            session, tenant.org.id, "member_invited", [tenant.user.email]
        ) == []
        assert filter_recipients_by_preference(
            session, tenant.org.id, "credential_created", [tenant.user.email]
        ) == [tenant.user.email]
        assert filter_recipients_by_preference(
            session, tenants["beta"].org.id, "member_invited", [tenant.user.email]
        ) == [tenant.user.email]