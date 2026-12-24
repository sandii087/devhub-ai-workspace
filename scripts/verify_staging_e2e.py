#!/usr/bin/env python3
"""Synthetic end-to-end HTTP smoke test for a staged DevHub API.

This script creates only synthetic staging records (two users, one private
workspace, and one evaluation) and never prints passwords or bearer tokens. It
is meant to run against staging or a local staging-like server, not production.
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

PRODUCTION_HOSTS = {"devhub-ai-workspace.onrender.com"}


class E2EError(RuntimeError):
    pass


class E2EHTTPError(E2EError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 20.0,
) -> tuple[int, dict[str, str], Any]:
    request = Request(url, data=body, method=method, headers=headers or {})
    try:
        with urlopen(request, timeout=timeout) as response:  # noqa: S310 - operator-supplied URL
            raw = response.read().decode("utf-8")
            headers = {k.lower(): v for k, v in response.headers.items()}
            if "application/json" in headers.get("content-type", "") and raw:
                parsed: Any = json.loads(raw)
            else:
                parsed = raw or None
            return response.status, headers, parsed
    except HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8")[:300]
        except Exception:
            pass
        raise E2EHTTPError(exc.code, f"{method} {url} returned HTTP {exc.code}: {detail}") from None
    except URLError as exc:
        raise E2EError(f"{method} {url} failed: {exc.reason}") from None


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise E2EError(message)


def _expect_http_error(
    base_url: str,
    path: str,
    *,
    expected_status: int,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: float = 20.0,
    label: str | None = None,
) -> dict[str, str]:
    label = label or f"{method} {path}"
    try:
        _json_request(
            base_url,
            path,
            method=method,
            payload=payload,
            token=token,
            timeout=timeout,
        )
    except E2EHTTPError as exc:
        _expect(
            exc.status == expected_status,
            f"{label} expected HTTP {expected_status}, got {exc.status}",
        )
        return exc.headers if hasattr(exc, "headers") else {}
    raise E2EError(f"{label} unexpectedly succeeded (expected HTTP {expected_status})")


def _json_request(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: float = 20.0,
) -> tuple[int, dict[str, str], Any]:
    headers = {"Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return _request(base_url + path, method=method, headers=headers, body=body, timeout=timeout)


def _form_request(
    base_url: str,
    path: str,
    fields: dict[str, str],
    *,
    timeout: float = 20.0,
) -> tuple[int, dict[str, str], Any]:
    body = urlencode(fields).encode("utf-8")
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    return _request(base_url + path, method="POST", headers=headers, body=body, timeout=timeout)


def _expect_form_error(
    base_url: str,
    path: str,
    fields: dict[str, str],
    *,
    expected_status: int,
    timeout: float = 20.0,
    label: str,
) -> None:
    try:
        _form_request(base_url, path, fields, timeout=timeout)
    except E2EHTTPError as exc:
        _expect(
            exc.status == expected_status,
            f"{label} expected HTTP {expected_status}, got {exc.status}",
        )
        return
    raise E2EError(f"{label} unexpectedly succeeded (expected HTTP {expected_status})")


def run(
    base_url: str,
    origin: str | None,
    timeout: float,
    *,
    allow_production: bool = False,
    login_rate_limit: int = 10,
) -> dict[str, Any]:
    base_url = base_url.rstrip("/")
    host = (urlsplit(base_url).hostname or "").lower()
    if host in PRODUCTION_HOSTS and not allow_production:
        raise E2EError(
            f"Refusing to create synthetic records on production host {host!r}; "
            "use a staging URL or pass --allow-production with explicit approval"
        )
    summary: dict[str, Any] = {"base_url": base_url, "steps": []}

    def step(name: str, detail: Any = None) -> None:
        entry: dict[str, Any] = {"name": name, "status": "ok"}
        if detail is not None:
            entry["detail"] = detail
        summary["steps"].append(entry)

    _, _, root = _json_request(base_url, "/", timeout=timeout)
    _expect(root.get("version") == "2.0.0", f"unexpected API version: {root!r}")
    step("root", root)

    _, _, health = _json_request(base_url, "/health", timeout=timeout)
    _expect(health == {"status": "ok"}, f"unexpected health response: {health!r}")
    step("health")

    _, _, ready = _json_request(base_url, "/health/ready", timeout=timeout)
    _expect(ready.get("status") == "ok" and ready.get("database") == "ok", f"not ready: {ready!r}")
    step("readiness", ready)

    if origin:
        status, headers, _ = _request(
            base_url + "/api/auth/login",
            method="OPTIONS",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
            timeout=timeout,
        )
        _expect(status in (200, 204), f"CORS preflight returned {status}")
        allowed = headers.get("access-control-allow-origin")
        _expect(allowed in (origin, "*"), f"CORS origin not allowed: {allowed!r}")
        step("cors_preflight", {"origin": origin, "allow_origin": allowed})

    _, _, anonymous = _json_request(base_url, "/api/auth/me", timeout=timeout)
    _expect(anonymous == {"username": "anonymous", "role": "guest"}, f"bad anonymous shape: {anonymous!r}")
    step("anonymous_me")

    _expect_http_error(
        base_url,
        "/api/workspaces/",
        expected_status=401,
        token="not-a-valid-jwt",
        timeout=timeout,
        label="invalid bearer token",
    )
    for path, payload, label in (
        (
            "/api/agents/code-review/",
            {"code": "x = 1\n", "language": "python"},
            "code review",
        ),
        (
            "/api/evaluations/",
            {"agent_name": "code-review", "output": "def f(): pass"},
            "evaluation",
        ),
    ):
        _expect_http_error(
            base_url,
            path,
            expected_status=401,
            method="POST",
            payload=payload,
            timeout=timeout,
            label=f"unauthenticated {label}",
        )
    step("auth_required_ai")

    stamp = f"{int(time.time())}_{secrets.token_hex(3)}"
    username = f"e2e_{stamp}"
    isolation_username = f"e2e_b_{stamp}"
    password = secrets.token_urlsafe(24)
    summary["synthetic_username"] = username
    summary["synthetic_isolation_username"] = isolation_username

    _, _, registered = _form_request(
        base_url,
        "/api/auth/register",
        {"username": username, "password": password},
        timeout=timeout,
    )
    _expect(registered.get("token_type") == "bearer" and registered.get("access_token"), "register failed")
    _expect(
        registered.get("user") == {"username": username, "role": "viewer"},
        f"unexpected registered user: {registered.get('user')!r}",
    )
    step("register", {"username": username, "role": "viewer"})

    _expect_form_error(
        base_url,
        "/api/auth/register",
        {"username": username, "password": password},
        expected_status=409,
        timeout=timeout,
        label="duplicate registration",
    )
    step("duplicate_registration_rejected")

    _expect_form_error(
        base_url,
        "/api/auth/login",
        {"username": username, "password": "wrong-password"},
        expected_status=401,
        timeout=timeout,
        label="wrong password login",
    )
    step("wrong_password_rejected")

    _, _, logged_in = _form_request(
        base_url,
        "/api/auth/login",
        {"username": username, "password": password},
        timeout=timeout,
    )
    _expect(logged_in.get("token_type") == "bearer" and logged_in.get("access_token"), "login failed")
    _expect(logged_in.get("user", {}).get("username") == username, "login returned wrong user")
    login_token = logged_in["access_token"]
    step("login", {"username": username})

    _, _, me = _json_request(base_url, "/api/auth/me", token=login_token, timeout=timeout)
    _expect(me == {"username": username, "role": "viewer"}, f"unexpected /me response: {me!r}")
    step("authenticated_me", {"username": username})

    # Request validation: reject blank/oversized/unknown fields and bad agents.
    validation_cases = (
        ("/api/workspaces/", {"name": "Spoof", "owner_id": 1}),
        ("/api/agents/code-review/", {"code": "   ", "language": "python"}),
        ("/api/agents/code-review/", {"code": "x = 1", "language": "ruby"}),
        ("/api/agents/code-review/", {"code": "x = 1", "language": "python", "owner_id": 1}),
        ("/api/evaluations/", {"agent_name": "unknown-agent", "output": "x"}),
        ("/api/evaluations/", {"agent_name": "code-review", "output": "   "}),
        ("/api/evaluations/", {"agent_name": "code-review", "output": "x", "owner_id": 1}),
    )
    for path, payload in validation_cases:
        _expect_http_error(
            base_url,
            path,
            expected_status=422,
            method="POST",
            payload=payload,
            token=login_token,
            timeout=timeout,
            label=f"validation {path} {sorted(payload)}",
        )
    step("request_validation", {"cases": len(validation_cases)})

    _, _, workspace = _json_request(
        base_url,
        "/api/workspaces/",
        method="POST",
        payload={"name": "E2E Staging Workspace", "description": "synthetic staging e2e", "is_private": True},
        token=login_token,
        timeout=timeout,
    )
    _expect(workspace.get("name") == "E2E Staging Workspace", f"workspace create failed: {workspace!r}")
    _expect(
        isinstance(workspace.get("owner_id"), int) and workspace.get("is_private") is True,
        f"workspace owner/privacy wrong: {workspace!r}",
    )
    summary["workspace_id"] = workspace["id"]
    step("workspace_create", {"id": workspace["id"], "owner_id": workspace["owner_id"]})

    _, _, listed = _json_request(base_url, "/api/workspaces/", token=login_token, timeout=timeout)
    _expect(
        isinstance(listed, list) and any(item.get("id") == workspace["id"] for item in listed),
        "created workspace missing from list",
    )
    step("workspace_list", {"count": len(listed)})

    _, _, review = _json_request(
        base_url,
        "/api/agents/code-review/",
        method="POST",
        payload={"code": "def add(a, b):\n    return a + b\n", "language": "python"},
        token=login_token,
        timeout=timeout,
    )
    output = review.get("output")
    output_text = json.dumps(output) if not isinstance(output, str) else output
    _expect(
        review.get("agent") == "code-review" and "complexity" in output_text.lower(),
        "code review failed",
    )
    _expect(isinstance(review.get("owner_id"), int), "code review did not return owner_id")
    _expect(
        workspace.get("owner_id") == review["owner_id"],
        "workspace and code review owner_id mismatch",
    )
    step("code_review", {"agent": review.get("agent")})

    _, _, evaluation = _json_request(
        base_url,
        "/api/evaluations/",
        method="POST",
        payload={"agent_name": "code-review", "output": "def f(): pass"},
        token=login_token,
        timeout=timeout,
    )
    _expect(evaluation.get("agent_name") == "code-review", "evaluation failed")
    _expect(evaluation.get("verdict") in {"pass", "fail", "needs_review"}, "unexpected verdict")
    _expect(
        isinstance(evaluation.get("id"), int)
        and isinstance(evaluation.get("owner_id"), int)
        and evaluation["owner_id"] == review["owner_id"],
        f"unexpected evaluation ownership: {evaluation!r}",
    )
    step("evaluation", {"verdict": evaluation.get("verdict")})

    _, _, evaluations = _json_request(base_url, "/api/evaluations/", token=login_token, timeout=timeout)
    _expect(
        isinstance(evaluations, list)
        and any(item.get("id") == evaluation["id"] for item in evaluations)
        and all(item.get("owner_id") == evaluation["owner_id"] for item in evaluations),
        f"owned evaluation listing failed: {evaluations!r}",
    )
    step("evaluation_list", {"count": len(evaluations)})

    # A second synthetic user must not see the first user's private data.
    _, _, second_registered = _form_request(
        base_url,
        "/api/auth/register",
        {"username": isolation_username, "password": password},
        timeout=timeout,
    )
    second_token = second_registered.get("access_token")
    _expect(bool(second_token), "second user registration failed")
    second_headers = {"Authorization": f"Bearer {second_token}"}
    _, _, second_evals = _json_request(base_url, "/api/evaluations/", token=second_token, timeout=timeout)
    _expect(second_evals == [], f"evaluation isolation failed: {second_evals!r}")
    _, _, second_workspaces = _json_request(
        base_url, "/api/workspaces/", token=second_token, timeout=timeout
    )
    _expect(
        isinstance(second_workspaces, list)
        and all(item.get("id") != workspace["id"] for item in second_workspaces),
        "private workspace leaked to another user",
    )
    _expect_http_error(
        base_url,
        f"/api/workspaces/{workspace['id']}",
        expected_status=404,
        token=second_token,
        timeout=timeout,
        label="cross-user private workspace fetch",
    )
    _, _, second_review = _json_request(
        base_url,
        "/api/agents/code-review/",
        method="POST",
        payload={"code": "x = 1\n", "language": "python"},
        token=second_token,
        timeout=timeout,
    )
    _expect(
        second_review.get("owner_id") != review["owner_id"],
        "second user received first user's owner_id",
    )
    step("multi_user_isolation", {"second_username": isolation_username})

    # Login rate limiting: use a fresh nonexistent username so no real account
    # is locked and no rows are created. Rejected requests do not consume it.
    rate_limited_username = f"ratelimit_{stamp}"
    for attempt in range(login_rate_limit):
        _expect_form_error(
            base_url,
            "/api/auth/login",
            {"username": rate_limited_username, "password": "not-the-password"},
            expected_status=401,
            timeout=timeout,
            label=f"login rate-limit probe {attempt + 1}",
        )
    try:
        _form_request(
            base_url,
            "/api/auth/login",
            {"username": rate_limited_username, "password": "not-the-password"},
            timeout=timeout,
        )
    except E2EHTTPError as exc:
        _expect(exc.status == 429, f"expected login rate limit 429, got {exc.status}")
    else:
        raise E2EError("login rate limit did not trigger")
    step("login_rate_limit", {"limit": login_rate_limit})

    summary["ok"] = True
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--origin", default=None, help="Optional frontend origin to test CORS preflight")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument(
        "--login-rate-limit",
        type=int,
        default=10,
        help="Expected LOGIN_RATE_LIMIT_PER_MINUTE for the staging backend (default 10)",
    )
    parser.add_argument(
        "--allow-production",
        action="store_true",
        help="Override the production-host guard (requires separate explicit approval)",
    )
    args = parser.parse_args(argv)
    try:
        result = run(
            args.base_url,
            args.origin,
            args.timeout,
            allow_production=args.allow_production,
            login_rate_limit=args.login_rate_limit,
        )
    except E2EError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
