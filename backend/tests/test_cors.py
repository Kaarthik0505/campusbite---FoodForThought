import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.main import app, fastapi_app
from app.models.enums import Role
from app.models.user import User

FRONTEND_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


@pytest.mark.parametrize("origin", FRONTEND_ORIGINS)
def test_login_preflight_allows_development_origins(client, origin: str) -> None:
    response = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "POST" in response.headers["access-control-allow-methods"]
    allowed_headers = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers
    assert "access-control-allow-credentials" not in response.headers


def test_login_post_reaches_auth_endpoint_with_cors_headers(client, db) -> None:
    user = User(
        email="cors.student@campusbite.local",
        full_name="CORS Test Student",
        hashed_password=hash_password("test-password"),
        role=Role.STUDENT,
    )
    db.add(user)
    db.commit()

    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": "http://localhost:3000"},
        json={"email": user.email, "password": "test-password"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.json()["access_token"]


def test_health_endpoint_still_has_cors_headers(client) -> None:
    response = client.get(
        "/api/v1/health",
        headers={"Origin": "http://127.0.0.1:3000"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"


def test_development_settings_default_to_loopback_frontend_origins() -> None:
    settings = Settings(
        environment="development",
        cors_allowed_origins=[],
    )

    assert settings.cors_allowed_origins == list(FRONTEND_ORIGINS)


def test_non_development_settings_require_explicit_cors_origins() -> None:
    with pytest.raises(ValidationError, match="CAMPUSBITE_CORS_ALLOWED_ORIGINS"):
        Settings(
            environment="production",
            database_url="postgresql+psycopg://user:strong-db-secret@localhost/campusbite",
            secret_key="a-strong-signing-secret-for-tests",
            cors_allowed_origins=[],
        )


def test_cors_settings_reject_wildcard_origin() -> None:
    with pytest.raises(ValidationError, match="wildcards"):
        Settings(
            environment="production",
            database_url="postgresql+psycopg://user:strong-db-secret@localhost/campusbite",
            secret_key="a-strong-signing-secret-for-tests",
            cors_allowed_origins=["*"],
        )


def test_non_development_settings_reject_loopback_origins() -> None:
    with pytest.raises(ValidationError, match="only allowed in development"):
        Settings(
            environment="production",
            database_url="postgresql+psycopg://user:strong-db-secret@localhost/campusbite",
            secret_key="a-strong-signing-secret-for-tests",
            cors_allowed_origins=["http://localhost:3000"],
        )


def test_unlisted_origin_is_not_allowed(client) -> None:
    response = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_unhandled_error_response_is_cors_wrapped() -> None:
    path = "/_test/cors-unhandled-error"

    def raise_error() -> None:
        raise RuntimeError("forced CORS error-path test")

    fastapi_app.add_api_route(path, raise_error, methods=["GET"])
    route = next(
        route
        for route in fastapi_app.router.routes
        if getattr(route, "path", None) == path
    )
    original_scheduler_setting = getattr(app.state, "disable_slot_scheduler", False)
    app.state.disable_slot_scheduler = True
    allowed_origin = get_settings().cors_allowed_origins[0]

    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            response = test_client.get(path, headers={"Origin": allowed_origin})
            preflight = test_client.options(
                path,
                headers={
                    "Origin": allowed_origin,
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": (
                        "authorization,content-type,idempotency-key"
                    ),
                },
            )
    finally:
        fastapi_app.router.routes.remove(route)
        app.state.disable_slot_scheduler = original_scheduler_setting

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == allowed_origin
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == allowed_origin
    allowed_headers = preflight.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed_headers
    assert "idempotency-key" in allowed_headers
