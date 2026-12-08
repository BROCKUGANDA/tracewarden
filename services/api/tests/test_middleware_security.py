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

    def test_disabled_when_zero(self) -> None:
        with TestClient(_app(rate_limit_per_minute=0)) as client:
            for _ in range(10):
                assert client.get("/api/v1/me").status_code == 401
