"""Authentication and role enforcement, exercised with auth switched on.

The rest of the suite runs with authentication disabled (the local default).
These tests temporarily enable it on the isolated test database and verify the
bearer-token flow, role checks and token rejection end to end.
"""

from __future__ import annotations

import pytest

from app.config import settings


@pytest.fixture()
def auth_enabled(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    yield


def _login(client, username: str, password: str):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_protected_routes_require_a_bearer_token(client, auth_enabled):
    assert client.get("/api/auth/status").json() == {"enabled": True}
    response = client.get("/api/datasets")
    assert response.status_code == 401
    assert "bearer" in response.json()["detail"].lower()


def test_admin_can_log_in_and_read_identity(client, auth_enabled):
    response = _login(client, "admin", "admin123")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["role"] == "admin"

    me = client.get("/api/auth/me", headers=_auth(body["access_token"]))
    assert me.status_code == 200
    assert me.json() == {"authenticated": True, "role": "admin", "username": "admin"}


def test_bad_password_and_unknown_token_are_rejected(client, auth_enabled):
    assert _login(client, "admin", "wrong-password").status_code == 401
    assert client.get("/api/datasets", headers=_auth("not-a-real-token")).status_code == 401


def test_roles_are_enforced_for_administration(client, auth_enabled):
    admin_token = _login(client, "admin", "admin123").json()["access_token"]

    created = client.post(
        "/api/users",
        headers=_auth(admin_token),
        json={"username": "analyst_user", "password": "strong-pass-1", "role": "analyst"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["role"] == "analyst"

    analyst_token = _login(client, "analyst_user", "strong-pass-1").json()["access_token"]

    # Analysts can read business data but cannot administer users or delete models.
    assert client.get("/api/datasets", headers=_auth(analyst_token)).status_code == 200
    assert client.get("/api/users", headers=_auth(analyst_token)).status_code == 403
    assert client.delete("/api/models/1", headers=_auth(analyst_token)).status_code == 403

    # The administrator retains access.
    listing = client.get("/api/users", headers=_auth(admin_token))
    assert listing.status_code == 200
    assert any(row["username"] == "analyst_user" for row in listing.json())
