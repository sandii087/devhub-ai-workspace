"""API-level regression tests using FastAPI's TestClient and PostgreSQL."""

from __future__ import annotations


def _register(client, username="alice", password="password1"):
    response = client.post(
        "/api/auth/register", data={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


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
    me = client.get("/api/auth/me", headers=_auth(token))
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


def test_register_validation(client):
    short_password = client.post(
        "/api/auth/register", data={"username": "shorty", "password": "short"}
    )
    assert short_password.status_code == 422
    bad_username = client.post(
        "/api/auth/register", data={"username": "a!", "password": "password1"}
    )
    assert bad_username.status_code == 422
    too_long = client.post(
        "/api/auth/register", data={"username": "longpass", "password": "x" * 129}
    )
    assert too_long.status_code == 422


def test_duplicate_registration_is_conflict(client):
    _register(client)
    response = client.post(
        "/api/auth/register", data={"username": "alice", "password": "password1"}
    )
    assert response.status_code == 409


def test_invalid_and_tampered_tokens_rejected(client):
    _register(client)
    for token in ("not-a-jwt", "eyJhbGciOiJub25lIn0.eyJzdWIiOiJhbGljZSJ9."):
        response = client.get("/api/workspaces/", headers=_auth(token))
        assert response.status_code == 401, token


def test_workspace_endpoint_requires_auth_and_uses_owner(client):
    unauthorized = client.post("/api/workspaces/", json={"name": "Nope"})
    assert unauthorized.status_code == 401

    token = _register(client)["access_token"]
    headers = _auth(token)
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

    fetched = client.get(f"/api/workspaces/{body['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]


def test_workspace_request_validation(client):
    token = _register(client)["access_token"]
    headers = _auth(token)
    for payload in (
        {"name": "   "},
        {"name": "x" * 201},
        {"name": "Valid", "description": "x" * 2001},
        {"name": "Valid", "owner_id": 999},
        {"name": "Valid", "is_private": "not-a-boolean"},
    ):
        response = client.post("/api/workspaces/", json=payload, headers=headers)
        assert response.status_code == 422, (payload, response.text)


def test_code_review_endpoint(client):
    payload = {"code": "def add(a, b):\n    return a + b\n", "language": "python"}
    anonymous = client.post("/api/agents/code-review/", json=payload)
    assert anonymous.status_code == 401

    registered = _register(client)
    response = client.post(
        "/api/agents/code-review/", json=payload, headers=_auth(registered["access_token"])
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["agent"] == "code-review"
    assert body["owner_id"] == 1
    assert "complexity" in body["output"]


def test_code_review_request_validation(client):
    token = _register(client)["access_token"]
    headers = _auth(token)
    for payload in (
        {"code": ""},
        {"code": "   "},
        {"code": "x" * 50_001},
        {"code": "print(1)", "language": "javascript"},
        {"code": "print(1)", "extra": "field"},
    ):
        response = client.post("/api/agents/code-review/", json=payload, headers=headers)
        assert response.status_code == 422, (payload, response.text)


def test_evaluation_endpoint_persists_verdict(client):
    from devhub.database import get_evaluations

    anonymous = client.post(
        "/api/evaluations/", json={"agent_name": "code-review", "output": "def f(): pass"}
    )
    assert anonymous.status_code == 401

    registered = _register(client)
    response = client.post(
        "/api/evaluations/",
        json={"agent_name": "code-review", "output": "def f(): pass"},
        headers=_auth(registered["access_token"]),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["agent_name"] == "code-review"
    assert body["verdict"] in {"pass", "fail", "needs_review"}
    assert body["owner_id"] == 1
    assert isinstance(body["id"], int)

    stored = get_evaluations(agent_name="code-review", user_id=body["owner_id"])
    assert len(stored) == 1
    assert stored[0]["actual_output"] == "def f(): pass"
    assert stored[0]["verdict"] == body["verdict"]

    listed = client.get("/api/evaluations/", headers=_auth(registered["access_token"]))
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [body["id"]]


def test_evaluation_isolation_between_users(client):
    alice = _register(client, "alice")
    bob = _register(client, "bob")
    alice_headers = _auth(alice["access_token"])
    bob_headers = _auth(bob["access_token"])

    created = client.post(
        "/api/evaluations/",
        json={"agent_name": "code-review", "output": "def add(a, b): return a + b"},
        headers=alice_headers,
    )
    assert created.status_code == 200, created.text
    alice_eval_id = created.json()["id"]

    bob_list = client.get("/api/evaluations/", headers=bob_headers)
    assert bob_list.status_code == 200
    assert bob_list.json() == []
    bob_anonymous = client.get("/api/evaluations/")
    assert bob_anonymous.status_code == 401

    alice_list = client.get("/api/evaluations/", headers=alice_headers)
    assert [item["id"] for item in alice_list.json()] == [alice_eval_id]


def test_evaluation_request_validation(client):
    token = _register(client)["access_token"]
    headers = _auth(token)
    for payload in (
        {"agent_name": "code-review", "output": ""},
        {"agent_name": "code-review", "output": "   "},
        {"agent_name": "code-review", "output": "x" * 20_001},
        {"agent_name": "unknown-agent", "output": "ok"},
        {"agent_name": "code-review", "output": "ok", "owner_id": 99},
    ):
        response = client.post("/api/evaluations/", json=payload, headers=headers)
        assert response.status_code == 422, (payload, response.text)


def test_workspace_isolation_through_api(client):
    alice = _register(client, "alice")
    bob = _register(client, "bob")
    alice_headers = _auth(alice["access_token"])
    bob_headers = _auth(bob["access_token"])

    private_ws = client.post(
        "/api/workspaces/", json={"name": "Alice private"}, headers=alice_headers
    ).json()
    public_ws = client.post(
        "/api/workspaces/",
        json={"name": "Alice public", "is_private": False},
        headers=alice_headers,
    ).json()

    alice_names = {item["name"] for item in client.get("/api/workspaces/", headers=alice_headers).json()}
    bob_names = {item["name"] for item in client.get("/api/workspaces/", headers=bob_headers).json()}
    assert alice_names == {"Alice private", "Alice public"}
    assert bob_names == {"Alice public"}

    assert client.get(f"/api/workspaces/{private_ws['id']}", headers=bob_headers).status_code == 404
    assert client.get(f"/api/workspaces/{public_ws['id']}", headers=bob_headers).status_code == 200
    assert client.get("/api/workspaces/999999", headers=bob_headers).status_code == 404


def test_code_review_rate_limit(client, monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_RATE_LIMIT_PER_MINUTE", "2")
    token = _register(client)["access_token"]
    headers = _auth(token)
    payload = {"code": "def add(a, b):\n    return a + b\n", "language": "python"}

    for _ in range(2):
        assert client.post("/api/agents/code-review/", json=payload, headers=headers).status_code == 200
    limited = client.post("/api/agents/code-review/", json=payload, headers=headers)
    assert limited.status_code == 429
    assert limited.json()["detail"] == "Rate limit exceeded; try again later"
    assert int(limited.headers["Retry-After"]) >= 1

    # Another authenticated user has a separate bucket.
    other = _register(client, "otheruser")["access_token"]
    assert (
        client.post(
            "/api/agents/code-review/", json=payload, headers=_auth(other)
        ).status_code
        == 200
    )


def test_evaluation_rate_limit(client, monkeypatch):
    monkeypatch.setenv("EVALUATION_RATE_LIMIT_PER_MINUTE", "1")
    token = _register(client)["access_token"]
    headers = _auth(token)
    payload = {"agent_name": "code-review", "output": "def add(a, b): return a + b"}

    assert client.post("/api/evaluations/", json=payload, headers=headers).status_code == 200
    limited = client.post("/api/evaluations/", json=payload, headers=headers)
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After")


def test_login_and_register_rate_limits(client, monkeypatch):
    monkeypatch.setenv("LOGIN_RATE_LIMIT_PER_MINUTE", "2")
    _register(client)
    for _ in range(2):
        assert (
            client.post(
                "/api/auth/login", data={"username": "alice", "password": "wrong"}
            ).status_code
            == 401
        )
    limited = client.post(
        "/api/auth/login", data={"username": "alice", "password": "password1"}
    )
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After")

    monkeypatch.setenv("REGISTER_RATE_LIMIT_PER_MINUTE", "1")
    from devhub.rate_limit import rate_limiter

    rate_limiter.reset()
    assert (
        client.post(
            "/api/auth/register", data={"username": "first", "password": "password1"}
        ).status_code
        == 200
    )
    blocked = client.post(
        "/api/auth/register", data={"username": "second", "password": "password1"}
    )
    assert blocked.status_code == 429


def test_internal_errors_are_not_leaked(client, monkeypatch):
    token = _register(client)["access_token"]
    from sqlalchemy.exc import SQLAlchemyError

    import devhub.main as main_module

    def broken_readiness():
        raise RuntimeError("postgresql://owner:super-secret@db.internal:5432/neondb")

    monkeypatch.setattr(main_module, "get_engine", broken_readiness)
    ready = client.get("/health/ready")
    assert ready.status_code == 503
    assert ready.json() == {"detail": "Service unavailable"}
    assert "super-secret" not in ready.text
    assert "postgresql" not in ready.text

    def broken_workspaces(_user_id):
        raise SQLAlchemyError("SELECT * FROM secret_table WHERE password = 'super-secret'")

    monkeypatch.setattr(main_module, "get_workspaces", broken_workspaces)
    failed = client.get("/api/workspaces/", headers=_auth(token))
    assert failed.status_code == 500
    assert failed.json() == {"detail": "Internal server error"}
    assert "secret" not in failed.text.lower()
