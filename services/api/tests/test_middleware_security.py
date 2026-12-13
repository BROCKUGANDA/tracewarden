"""OWASP hardening: security response headers, CORS surface, rate limiting."""

from fastapi.testclient import TestClient

from tracewarden_api.config import Settings
from tracewarden_api.db import init_db
from tracewarden_api.main import create_app


def _app(**overrides):
    application = create_app(_settings(**overrides))
    init_db(application.state.engine)
    return application


def _settings(**overrides) -> Settings:
    import os

    defaults = dict(
        _env_file=None,
        database_url=os.environ.get("TRACEWARDEN_TEST_DATABASE_URL", "sqlite://"),
        environment="test",
    )
    defaults.update(overrides)
    return Settings(**defaults)


class TestSecurityHeaders:
    def test_headers_on_health_response(self, client: TestClient) -> None:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"

    def test_healthz_reports_the_serving_apps_configured_version(self) -> None:
        app = _app(version="9.9.9-testversion")
        response = TestClient(app).get("/healthz")
        assert response.status_code == 200
        assert response.json()["version"] == "9.9.9-testversion"

    def test_hsts_only_in_production(self, client: TestClient) -> None:
        # Non-production apps must not pin HSTS (local HTTP development).
        assert "Strict-Transport-Security" not in client.get("/healthz").headers
        app = _app(
            environment="production",
            public_app_url="https://tracewarden.test",
            gamma_network="finney",
            gamma_netuid=1,
            rate_limit_backend="redis",
            redis_url="redis://:test-password@127.0.0.1:6379/0",
            webhook_secret_encryption_key="x" * 32,
            webhook_signing_secret="managed-test-signing-secret",
            payment_provider="paystack",
        )
        response = TestClient(app).get("/healthz")
        assert response.status_code == 200
        assert response.headers["Strict-Transport-Security"].startswith("max-age=")

    def test_headers_on_error_response(self, client: TestClient) -> None:
        # 401s are the most likely response to be reflected cross-site; they
        # must carry the same baseline.
        response = client.get("/api/v1/me")
        assert response.status_code == 401
        assert response.headers["X-Frame-Options"] == "DENY"

    def test_api_responses_are_not_cacheable(self, client: TestClient) -> None:
        response = client.get("/api/v1/me")
        assert response.headers["Cache-Control"] == "no-store"
        health = client.get("/healthz")
        # Health probes may be cached by infrastructure; only /api/* is pinned.
        assert health.headers.get("Cache-Control") != "no-store"

    def test_readiness_fails_if_shared_rate_limit_backend_is_unavailable(self) -> None:
        app = _app()

        class BrokenLimiter:
            def ping(self) -> None:
                raise OSError("redis unavailable")

        with TestClient(app) as client:
            app.state.rate_limiter = BrokenLimiter()
            response = client.get("/readyz")

        assert response.status_code == 503
        assert response.json() == {
            "status": "unavailable",
            "database": "ok",
            "rate_limiter": "error",
        }


class TestCors:
    def test_preflight_allowed_origin(self, client: TestClient) -> None:
        response = client.options(
            "/api/v1/me",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://localhost:3000"

    def test_preflight_unknown_origin_not_allowed(self, client: TestClient) -> None:
        response = client.options(
            "/api/v1/me",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in response.headers

    def test_methods_are_restricted(self, client: TestClient) -> None:
        response = client.options(
            "/api/v1/me",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "TRACE",
            },
        )
        allow = response.headers.get("access-control-allow-methods", "")
        assert "TRACE" not in allow


class TestRateLimit:
    def test_throttles_after_limit_with_problem_response(self) -> None:
        with TestClient(_app(rate_limit_per_minute=3)) as client:
            # Health endpoints are exempt and must stay reachable.
            assert client.get("/healthz").status_code == 200
            for _ in range(3):
                response = client.get("/api/v1/me")
                assert response.status_code == 401
                assert int(response.headers["X-RateLimit-Remaining"]) >= 0

            throttled = client.get("/api/v1/me")
            assert throttled.status_code == 429
            assert throttled.headers["Retry-After"] >= "1"
            body = throttled.json()
            assert body["title"] == "Too Many Requests"
            assert body["status"] == 429
            # The 429 itself still carries the security-header baseline.
            assert throttled.headers["X-Frame-Options"] == "DENY"

    def test_identities_are_bucketed_separately(self) -> None:
        with TestClient(_app(rate_limit_per_minute=1)) as client:
            first = client.get("/api/v1/me", headers={"X-API-Key": "twk_aaaa"})
            second = client.get("/api/v1/me", headers={"X-API-Key": "twk_bbbb"})
            # Different credentials get their own windows.
            assert first.status_code == 401
            assert second.status_code == 401
            assert client.get("/api/v1/me", headers={"X-API-Key": "twk_aaaa"}).status_code == 429

    def test_authenticated_tenant_limit_is_shared_across_credentials(self) -> None:
        from sqlalchemy import select

        from tracewarden_api.models import ApiCredential, Membership, Organization, Role, User
        from tracewarden_api.security import generate_api_key, hash_api_key, key_prefix

        app = _app(rate_limit_per_minute=2)
        with TestClient(app) as client:
            with app.state.session_factory() as session:
                org = Organization(name="Shared quota", slug="shared-quota")
                user = User(email="owner@shared-quota.test", display_name="Quota owner")
                session.add_all([org, user])
                session.flush()
                owner = session.scalar(select(Role).where(Role.slug == "owner"))
                assert owner is not None
                session.add(Membership(tenant_id=org.id, user_id=user.id, role_id=owner.id))

                keys = [generate_api_key(), generate_api_key()]
                for index, key in enumerate(keys):
                    session.add(
                        ApiCredential(
                            tenant_id=org.id,
                            user_id=user.id,
                            name=f"quota key {index}",
                            prefix=key_prefix(key, 8),
                            hashed_key=hash_api_key(key),
                        )
                    )
                session.commit()

            first = client.get("/api/v1/me", headers={"Authorization": f"Bearer {keys[0]}"})
            second = client.get("/api/v1/me", headers={"Authorization": f"Bearer {keys[1]}"})
            over_tenant_quota = client.get(
                "/api/v1/me", headers={"Authorization": f"Bearer {keys[0]}"}
            )

        assert first.status_code == second.status_code == 200
        assert over_tenant_quota.status_code == 429
        assert over_tenant_quota.json()["code"] == "rate-limited"
        assert over_tenant_quota.headers["X-RateLimit-Remaining"] == "0"

    def test_shared_limiter_failure_fails_closed(self) -> None:
        from fastapi import FastAPI

        from tracewarden_api.middleware import RateLimitMiddleware

        class BrokenLimiter:
            def consume(self, bucket: str, *, limit: int, window_seconds: int = 60):
                raise OSError("redis unavailable")

        application = FastAPI()

        @application.get("/api/v1/resource")
        def resource() -> dict[str, str]:
            return {"status": "ok"}

        application.add_middleware(
            RateLimitMiddleware, limit_per_minute=5, limiter=BrokenLimiter()
        )
        with TestClient(application) as client:
            response = client.get("/api/v1/resource")

        assert response.status_code == 503
        assert response.json()["code"] == "rate-limit-unavailable"

    def test_disabled_when_zero(self) -> None:
        with TestClient(_app(rate_limit_per_minute=0)) as client:
            for _ in range(10):
                assert client.get("/api/v1/me").status_code == 401


class TestRequestBodyLimit:
    def test_rejects_oversized_content_length_before_route_processing(self) -> None:
        with TestClient(_app(max_request_body_bytes=1024)) as client:
            response = client.post(
                "/api/v1/traces",
                content=b"x" * 1025,
                headers={"Content-Type": "application/json"},
            )

        assert response.status_code == 413, response.text
        assert response.json()["code"] == "payload-too-large"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Request-ID"]

    def test_uses_configured_api_prefix(self) -> None:
        with TestClient(
            _app(api_v1_prefix="/edge/v1", max_request_body_bytes=1024)
        ) as client:
            response = client.post(
                "/edge/v1/traces",
                content=b"x" * 1025,
                headers={"Content-Type": "application/json"},
            )

        assert response.status_code == 413, response.text
        assert response.json()["code"] == "payload-too-large"

    def test_rejects_oversized_stream_without_content_length(self) -> None:
        def chunks():
            yield b"x" * 700
            yield b"x" * 700

        with TestClient(_app(max_request_body_bytes=1024)) as client:
            response = client.post(
                "/api/v1/traces",
                content=chunks(),
                headers={"Content-Type": "application/json"},
            )

        assert response.status_code == 413, response.text
        assert response.json()["code"] == "payload-too-large"
