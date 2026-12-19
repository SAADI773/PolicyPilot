"""Tests for B2 rate limiting on auth and proposal evaluation endpoints."""

from __future__ import annotations

from uuid import uuid4

from app.config import settings
from app.models import User
from app.rate_limit import SlidingWindowRateLimiter
from app.security import hash_password


def _create_user_and_token(client, SessionLocal) -> tuple[str, dict[str, str]]:
    email = f"rl_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"
    db = SessionLocal()
    try:
        user = User(email=email, password_hash=hash_password(password), role="reviewer")
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id
    finally:
        db.close()

    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return user_id, {"Authorization": f"Bearer {token}"}


def test_login_rate_limit_shared_across_root_and_api_prefix(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_login_max_requests", 3)
    monkeypatch.setattr(settings, "rate_limit_login_window_seconds", 60)

    payload = {"email": "missing@example.com", "password": "WrongPassword!"}
    assert client.post("/auth/login", json=payload).status_code == 401
    assert client.post("/api/auth/login", json=payload).status_code == 401
    assert client.post("/auth/login", json=payload).status_code == 401

    limited = client.post("/api/auth/login", json=payload)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1
    assert limited.headers["X-RateLimit-Limit"] == "3"
    assert limited.headers["X-RateLimit-Remaining"] == "0"
    assert "Too many requests" in limited.json()["detail"]


def test_register_rate_limit_shared_across_root_and_api_prefix(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_register_max_requests", 2)
    monkeypatch.setattr(settings, "rate_limit_register_window_seconds", 60)

    r1 = client.post(
        "/auth/register",
        json={"email": f"u1_{uuid4().hex[:8]}@example.com", "password": "StrongPassword123!"},
    )
    r2 = client.post(
        "/api/auth/register",
        json={"email": f"u2_{uuid4().hex[:8]}@example.com", "password": "StrongPassword123!"},
    )
    assert r1.status_code == 201
    assert r2.status_code == 201

    r3 = client.post(
        "/auth/register",
        json={"email": f"u3_{uuid4().hex[:8]}@example.com", "password": "StrongPassword123!"},
    )
    assert r3.status_code == 429
    assert int(r3.headers["Retry-After"]) >= 1
    assert r3.headers["X-RateLimit-Limit"] == "2"


def test_evaluate_rate_limit_per_user_and_shared_across_eval_routes(
    client, SessionLocal, monkeypatch
):
    monkeypatch.setattr(settings, "llm_provider", "fallback")
    monkeypatch.setattr(settings, "rate_limit_evaluate_max_requests", 2)
    monkeypatch.setattr(settings, "rate_limit_evaluate_window_seconds", 60)

    _, hdr_a = _create_user_and_token(client, SessionLocal)
    _, hdr_b = _create_user_and_token(client, SessionLocal)

    # Unauthenticated calls return 401 and must not consume a user's bucket
    assert client.post("/proposals/evaluate", json={"raw_text": "hello"}).status_code == 401

    # User A creates a proposal and hits the shared evaluate limit across routes
    prop = client.post(
        "/proposals",
        headers=hdr_a,
        json={"title": "Test Proposal", "raw_text": "Purchase of $2,000 office supplies."},
    )
    assert prop.status_code == 201
    prop_id = prop.json()["id"]

    ev1 = client.post(f"/proposals/{prop_id}/evaluate", headers=hdr_a)
    assert ev1.status_code == 201
    eval_id = ev1.json()["id"]

    ev2 = client.post(
        "/api/proposals/evaluate",
        headers=hdr_a,
        json={"title": "Inline", "raw_text": "Another procurement request."},
    )
    assert ev2.status_code == 201

    # 3rd evaluation attempt (via /evaluations/{id}/reevaluate or /proposals/evaluate) -> 429
    ev3 = client.post(f"/evaluations/{eval_id}/reevaluate", headers=hdr_a)
    assert ev3.status_code == 429
    assert int(ev3.headers["Retry-After"]) >= 1
    assert ev3.headers["X-RateLimit-Limit"] == "2"
    assert ev3.headers["X-RateLimit-Remaining"] == "0"

    ev4 = client.post(
        "/proposals/evaluate",
        headers=hdr_a,
        json={"title": "Blocked", "raw_text": "Should be blocked."},
    )
    assert ev4.status_code == 429

    # User B has an independent quota and succeeds
    ev_b = client.post(
        "/proposals/evaluate",
        headers=hdr_b,
        json={"title": "User B", "raw_text": "Separate user bucket."},
    )
    assert ev_b.status_code == 201


def test_forwarded_for_ignored_unless_trust_proxy_headers_enabled(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_login_max_requests", 1)
    monkeypatch.setattr(settings, "rate_limit_login_window_seconds", 60)
    monkeypatch.setattr(settings, "trust_proxy_headers", False)

    payload = {"email": "nobody@example.com", "password": "WrongPassword!"}
    assert client.post("/auth/login", json=payload, headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 401
    # Spoofing a different X-Forwarded-For must NOT bypass the limit when untrusted
    assert client.post("/auth/login", json=payload, headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 429

    # When explicitly trusted, distinct forwarded IPs get distinct buckets
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    assert client.post("/auth/login", json=payload, headers={"X-Forwarded-For": "3.3.3.3"}).status_code == 401
    assert client.post("/auth/login", json=payload, headers={"X-Forwarded-For": "4.4.4.4"}).status_code == 401
    assert client.post("/auth/login", json=payload, headers={"X-Forwarded-For": "3.3.3.3"}).status_code == 429


def test_sliding_window_resets_after_window_elapses(monkeypatch):
    clock = {"now": 100.0}
    monkeypatch.setattr("app.rate_limit.time.monotonic", lambda: clock["now"])

    limiter = SlidingWindowRateLimiter()
    assert limiter.check("k", limit=2, window_seconds=10).allowed is True
    clock["now"] = 104.0
    assert limiter.check("k", limit=2, window_seconds=10).allowed is True
    blocked = limiter.check("k", limit=2, window_seconds=10)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds == 6

    # After the first hit exits the 10s window, a new request is allowed
    clock["now"] = 110.1
    assert limiter.check("k", limit=2, window_seconds=10).allowed is True


def test_rate_limit_can_be_disabled_via_setting(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "rate_limit_login_max_requests", 1)

    payload = {"email": "nobody@example.com", "password": "WrongPassword!"}
    assert client.post("/auth/login", json=payload).status_code == 401
    assert client.post("/auth/login", json=payload).status_code == 401
