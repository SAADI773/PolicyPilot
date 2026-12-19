"""Focused tests for rewrite violation RBAC, Gemini header/sanitization, no-fallback LLM failure, and 502 responses."""

from uuid import uuid4

import httpx

from app.agents.compliance_agent import FALLBACK_MODEL_NAME, run_compliance_evaluation
from app.config import settings
from app.models import Evaluation, Proposal, User
from app.security import hash_password
from app.services.ai_assist import _call_llm_json


def _seed_users_and_violation(client, SessionLocal, monkeypatch):
    """Create admin, owner reviewer, other reviewer, a policy, and a violation owned by owner."""
    monkeypatch.setattr(settings, "llm_provider", "fallback")
    pw = "StrongPassword123!"
    adm_email = f"adm_{uuid4().hex[:8]}@example.com"
    owner_email = f"own_{uuid4().hex[:8]}@example.com"
    other_email = f"oth_{uuid4().hex[:8]}@example.com"

    db = SessionLocal()
    try:
        db.add_all([
            User(email=adm_email, password_hash=hash_password(pw), role="admin"),
            User(email=owner_email, password_hash=hash_password(pw), role="reviewer"),
            User(email=other_email, password_hash=hash_password(pw), role="reviewer"),
        ])
        db.commit()
    finally:
        db.close()

    adm_hdr = {"Authorization": f"Bearer {client.post('/auth/login', json={'email': adm_email, 'password': pw}).json()['access_token']}"}
    own_hdr = {"Authorization": f"Bearer {client.post('/auth/login', json={'email': owner_email, 'password': pw}).json()['access_token']}"}
    oth_hdr = {"Authorization": f"Bearer {client.post('/auth/login', json={'email': other_email, 'password': pw}).json()['access_token']}"}

    assert client.post(
        "/api/policies",
        headers=adm_hdr,
        json={
            "name": "Encryption Policy",
            "category": "security",
            "content": "Customer PII must be encrypted at rest using AES-256 and TLS 1.3.",
        },
    ).status_code == 201

    ev = client.post(
        "/api/proposals/evaluate",
        headers=own_hdr,
        json={
            "title": "Plaintext Export",
            "raw_text": "Customer PII is stored in plaintext without encryption.",
        },
    )
    assert ev.status_code == 201
    data = ev.json()
    return adm_hdr, own_hdr, oth_hdr, data["proposal_id"], data["violations"][0]["id"]


def test_rewrite_violation_id_authorization(client, SessionLocal, monkeypatch):
    adm_hdr, own_hdr, oth_hdr, _, viol_id = _seed_users_and_violation(client, SessionLocal, monkeypatch)

    # Missing violation -> 404
    res_404 = client.post(
        "/api/proposals/rewrite",
        headers=own_hdr,
        json={"clause_text": "Some clause", "violation_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert res_404.status_code == 404

    # Other reviewer -> 403
    res_403 = client.post(
        "/api/proposals/rewrite",
        headers=oth_hdr,
        json={"clause_text": "Some clause", "violation_id": viol_id},
    )
    assert res_403.status_code == 403

    # Owner and admin -> 200
    assert client.post("/api/proposals/rewrite", headers=own_hdr, json={"clause_text": "Some clause", "violation_id": viol_id}).status_code == 200
    assert client.post("/api/proposals/rewrite", headers=adm_hdr, json={"clause_text": "Some clause", "violation_id": viol_id}).status_code == 200


def test_gemini_uses_header_and_sanitizes_403_error(client, SessionLocal, monkeypatch):
    _, own_hdr, _, prop_id, _ = _seed_users_and_violation(client, SessionLocal, monkeypatch)
    fake_key = "AIzaFakeSecretKey9876543210"
    captured: list[tuple[str, dict]] = []

    def fake_post(url, *args, **kwargs):
        captured.append((url, kwargs.get("headers") or {}))
        req = httpx.Request("POST", f"{url}?key={fake_key}")
        resp = httpx.Response(403, request=req)
        raise httpx.HTTPStatusError(
            f"Client error '403 Forbidden' for url 'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={fake_key}'",
            request=req,
            response=resp,
        )

    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", fake_key)
    monkeypatch.setattr("app.agents.compliance_agent.httpx.post", fake_post)
    monkeypatch.setattr("app.services.ai_assist.httpx.post", fake_post)

    # ai_assist also sends key in header, never in URL
    assert _call_llm_json("sys", {"a": 1}) is None

    res = client.post(f"/api/proposals/{prop_id}/evaluate", headers=own_hdr)
    assert res.status_code == 502
    body = res.json()

    # Header used, URL clean in both compliance_agent and ai_assist calls
    assert len(captured) == 2
    for url, headers in captured:
        assert "key=" not in url
        assert fake_key not in url
        assert headers.get("x-goog-api-key") == fake_key

    # Fake key never appears in returned body or stored DB row/steps
    assert fake_key not in res.text
    assert "http" not in (body["error_message"] or "").lower()
    db = SessionLocal()
    try:
        saved = db.query(Evaluation).filter(Evaluation.id == body["id"]).first()
        assert saved is not None
        assert saved.status == "failed"
        assert fake_key not in (saved.error_message or "")
    finally:
        db.close()


def test_llm_failure_has_no_heuristic_fallback_and_heuristic_is_labeled(client, SessionLocal, monkeypatch):
    _, own_hdr, _, prop_id, _ = _seed_users_and_violation(client, SessionLocal, monkeypatch)

    # Heuristic mode (LLM_PROVIDER=fallback) labels model_name and summary with "heuristic"
    monkeypatch.setattr(settings, "llm_provider", "fallback")
    ok_res = client.post(f"/api/proposals/{prop_id}/evaluate", headers=own_hdr)
    assert ok_res.status_code == 201
    assert "heuristic" in ok_res.json()["model_name"].lower()
    assert "heuristic" in ok_res.json()["summary"].lower()
    assert ok_res.json()["model_name"] == FALLBACK_MODEL_NAME

    # Configured LLM failure marks failed (no keyword fallback)
    def boom(*args, **kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "sk-TestSecretKey1234567890")
    monkeypatch.setattr("app.agents.compliance_agent.httpx.post", boom)

    db = SessionLocal()
    try:
        prop = db.query(Proposal).filter(Proposal.id == prop_id).first()
        out = run_compliance_evaluation(db=db, proposal=prop)
        assert out.evaluation.status == "failed"
        assert out.evaluation.result is None
        assert out.evaluation.compliance_score is None
        assert out.violations == []
        assert "heuristic" not in (out.evaluation.model_name or "").lower()
        assert "sk-TestSecretKey1234567890" not in (out.evaluation.error_message or "")
    finally:
        db.close()


def test_evaluate_endpoints_return_502_with_saved_failed_body(client, SessionLocal, monkeypatch):
    _, own_hdr, _, prop_id, _ = _seed_users_and_violation(client, SessionLocal, monkeypatch)

    def boom(*args, **kwargs):
        raise RuntimeError("Upstream LLM timeout sk-HiddenKey999999999")

    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "sk-HiddenKey999999999")
    monkeypatch.setattr("app.agents.compliance_agent.httpx.post", boom)

    # POST /proposals/{id}/evaluate -> 502 with saved failed evaluation
    r1 = client.post(f"/api/proposals/{prop_id}/evaluate", headers=own_hdr)
    assert r1.status_code == 502
    assert r1.json()["status"] == "failed"
    assert r1.json()["result"] is None
    assert r1.json()["compliance_score"] is None
    assert "sk-HiddenKey999999999" not in r1.text

    # POST /proposals/evaluate -> 502 with saved failed evaluation
    r2 = client.post(
        "/api/proposals/evaluate",
        headers=own_hdr,
        json={"title": "Inline Fail", "raw_text": "Customer PII stored in plaintext."},
    )
    assert r2.status_code == 502
    assert r2.json()["status"] == "failed"
    assert r2.json()["result"] is None
    assert r2.json()["compliance_score"] is None
    assert "sk-HiddenKey999999999" not in r2.text

    # Both failed evaluations are persisted in DB
    db = SessionLocal()
    try:
        for ev_id in (r1.json()["id"], r2.json()["id"]):
            ev = db.query(Evaluation).filter(Evaluation.id == ev_id).first()
            assert ev is not None and ev.status == "failed"
    finally:
        db.close()
