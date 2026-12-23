"""API-level regression tests using FastAPI's TestClient and PostgreSQL."""

from __future__ import annotations


def _register(client, username="alice", password="password1"):
    response = client.post(
        "/api/auth/register", data={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_root_asgi_entrypoint():
    import main

    assert main.app.title == "DevHub AI"
    assert main.app.version == "2.0.0"


def test_root_compatibility_shims():
    import agents
    import auth
    import database
    import models

    assert auth.UserRole.OWNER == "owner"
    assert callable(auth.create_access_token)
    assert callable(database.get_workspaces)
    assert hasattr(models, "User")
    assert hasattr(agents, "CodeReviewAgent")


def test_health_endpoints(client):
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"
    assert client.get("/").json()["version"] == "2.0.0"


def test_register_login_and_me(client):
    registered = _register(client)
    assert registered["token_type"] == "bearer"
    assert registered["user"] == {"username": "alice", "role": "viewer"}

    token = registered["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json() == {"username": "alice", "role": "viewer"}

    login = client.post(
        "/api/auth/login", data={"username": "alice", "password": "password1"}
    )
    assert login.status_code == 200
    assert login.json()["user"]["username"] == "alice"

    bad = client.post("/api/auth/login", data={"username": "alice", "password": "wrong"})
    assert bad.status_code == 401

    anonymous = client.get("/api/auth/me")
    assert anonymous.json() == {"username": "anonymous", "role": "guest"}


def test_duplicate_registration_is_conflict(client):
    _register(client)
    response = client.post(
        "/api/auth/register", data={"username": "alice", "password": "password1"}
    )
    assert response.status_code == 409


def test_workspace_endpoint_requires_auth_and_uses_owner(client):
    unauthorized = client.post("/api/workspaces/", json={"name": "Nope"})
    assert unauthorized.status_code == 401

    token = _register(client)["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/workspaces/", json={"name": "Live workspace", "description": "demo"}, headers=headers
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["name"] == "Live workspace"
    assert body["owner_id"] == 1
    assert body["is_private"] is True

    listed = client.get("/api/workspaces/", headers=headers)
    assert [item["name"] for item in listed.json()] == ["Live workspace"]


def test_code_review_endpoint(client):
    response = client.post(
        "/api/agents/code-review/",
        json={"code": "def add(a, b):\n    return a + b\n", "language": "python"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["agent"] == "code-review"
    assert "complexity" in body["output"]


def test_evaluation_endpoint_persists_verdict(client):
    from devhub.database import get_evaluations

    response = client.post(
        "/api/evaluations/", json={"agent_name": "code-review", "output": "def f(): pass"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["agent_name"] == "code-review"
    assert body["verdict"] in {"pass", "fail", "needs_review"}

    stored = get_evaluations(agent_name="code-review")
    assert len(stored) == 1
    assert stored[0]["actual_output"] == "def f(): pass"
    assert stored[0]["verdict"] == body["verdict"]


def test_workspace_isolation_through_api(client):
    alice = _register(client, "alice")
    bob = _register(client, "bob")
    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}

    client.post("/api/workspaces/", json={"name": "Alice private"}, headers=alice_headers)
    client.post(
        "/api/workspaces/",
        json={"name": "Alice public", "is_private": False},
        headers=alice_headers,
    )

    alice_names = {item["name"] for item in client.get("/api/workspaces/", headers=alice_headers).json()}
    bob_names = {item["name"] for item in client.get("/api/workspaces/", headers=bob_headers).json()}
    assert alice_names == {"Alice private", "Alice public"}
    assert bob_names == {"Alice public"}
