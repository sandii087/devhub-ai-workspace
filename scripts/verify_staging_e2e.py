#!/usr/bin/env python3
"""Synthetic end-to-end HTTP smoke test for a staged DevHub API.

This script creates only synthetic staging records (one user, one workspace,
and one evaluation) and never prints passwords or bearer tokens. It is meant
to run against staging or a local staging-like server, not production.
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
        raise E2EError(f"{method} {url} returned HTTP {exc.code}: {detail}") from None
    except URLError as exc:
        raise E2EError(f"{method} {url} failed: {exc.reason}") from None


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise E2EError(message)


def _json_request(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    token: str | None = None,
) -> tuple[int, dict[str, str], Any]:
    headers = {"Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return _request(base_url + path, method=method, headers=headers, body=body)


def _form_request(base_url: str, path: str, fields: dict[str, str]) -> tuple[int, dict[str, str], Any]:
    body = urlencode(fields).encode("utf-8")
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    return _request(base_url + path, method="POST", headers=headers, body=body)


def run(
    base_url: str,
    origin: str | None,
    timeout: float,
    *,
    allow_production: bool = False,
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

    _, _, root = _json_request(base_url, "/")
    _expect(root.get("version") == "2.0.0", f"unexpected API version: {root!r}")
    step("root", root)

    _, _, health = _json_request(base_url, "/health")
    _expect(health == {"status": "ok"}, f"unexpected health response: {health!r}")
    step("health")

    _, _, ready = _json_request(base_url, "/health/ready")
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

    _, _, anonymous = _json_request(base_url, "/api/auth/me")
    _expect(anonymous == {"username": "anonymous", "role": "guest"}, f"bad anonymous shape: {anonymous!r}")
    step("anonymous_me")

    username = f"e2e_{int(time.time())}_{secrets.token_hex(3)}"
    password = secrets.token_urlsafe(24)
    summary["synthetic_username"] = username

    _, _, registered = _form_request(
        base_url, "/api/auth/register", {"username": username, "password": password}
    )
    _expect(registered.get("token_type") == "bearer" and registered.get("access_token"), "register failed")
    _expect(
        registered.get("user") == {"username": username, "role": "viewer"},
        f"unexpected registered user: {registered.get('user')!r}",
    )
    token = registered["access_token"]
    step("register", {"username": username, "role": "viewer"})

    _, _, logged_in = _form_request(
        base_url, "/api/auth/login", {"username": username, "password": password}
    )
    _expect(logged_in.get("token_type") == "bearer" and logged_in.get("access_token"), "login failed")
    _expect(logged_in.get("user", {}).get("username") == username, "login returned wrong user")
    login_token = logged_in["access_token"]
    step("login", {"username": username})

    _, _, me = _json_request(base_url, "/api/auth/me", token=login_token)
    _expect(me == {"username": username, "role": "viewer"}, f"unexpected /me response: {me!r}")
    step("authenticated_me", {"username": username})

    _, _, workspace = _json_request(
        base_url,
        "/api/workspaces/",
        method="POST",
        payload={"name": "E2E Staging Workspace", "description": "synthetic staging e2e", "is_private": True},
        token=login_token,
    )
    _expect(workspace.get("name") == "E2E Staging Workspace", f"workspace create failed: {workspace!r}")
    _expect(
        isinstance(workspace.get("owner_id"), int) and workspace.get("is_private") is True,
        f"workspace owner/privacy wrong: {workspace!r}",
    )
    summary["workspace_id"] = workspace["id"]
    step("workspace_create", {"id": workspace["id"], "owner_id": workspace["owner_id"]})

    _, _, listed = _json_request(base_url, "/api/workspaces/", token=login_token)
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
    )
    output = review.get("output")
    output_text = json.dumps(output) if not isinstance(output, str) else output
    _expect(
        review.get("agent") == "code-review" and "complexity" in output_text.lower(),
        "code review failed",
    )
    step("code_review", {"agent": review.get("agent")})

    _, _, evaluation = _json_request(
        base_url,
        "/api/evaluations/",
        method="POST",
        payload={"agent_name": "code-review", "output": "def f(): pass"},
    )
    _expect(evaluation.get("agent_name") == "code-review", "evaluation failed")
    _expect(evaluation.get("verdict") in {"pass", "fail", "needs_review"}, "unexpected verdict")
    step("evaluation", {"verdict": evaluation.get("verdict")})

    # Keep token out of summary; avoid unused variable warnings while not exposing it.
    del token
    summary["ok"] = True
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--origin", default=None, help="Optional frontend origin to test CORS preflight")
    parser.add_argument("--timeout", type=float, default=20.0)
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
        )
    except E2EError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
