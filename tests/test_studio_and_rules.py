"""Comprehensive tests for app/routers/studio.py and app/routers/rules.py."""

from __future__ import annotations

from uuid import uuid4

from app.config import settings
from app.models import StudioAgent, StudioDocument, StudioRule, User
from app.security import hash_password


def _auth_header(client, SessionLocal, role: str = "reviewer") -> tuple[str, dict[str, str]]:
    email = f"{role}_{uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"
    db = SessionLocal()
    try:
        user = User(email=email, password_hash=hash_password(password), role=role)
        db.add(user)
        db.commit()
        db.refresh(user)
        uid = user.id
    finally:
        db.close()

    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return uid, {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_rules_full_crud_search_filters_and_permissions(client, SessionLocal):
    _, admin_hdr = _auth_header(client, SessionLocal, role="admin")
    _, rev_hdr = _auth_header(client, SessionLocal, role="reviewer")

    # Empty state returns []
    assert client.get("/rules", headers=admin_hdr).json() == []
    assert client.get("/rules", headers=rev_hdr).json() == []

    # Create active & paused rules as admin
    r_active = client.post(
        "/rules",
        headers=admin_hdr,
        json={
            "code": "sec-01",
            "title": "TLS Encryption Rule",
            "category": "security",
            "rule_text": "All traffic must use TLS 1.3 and AES-256 encryption.",
            "keywords": ["plaintext", "http://"],
            "status": "Active",
        },
    )
    assert r_active.status_code == 201
    active_id = r_active.json()["id"]
    assert r_active.json()["code"] == "SEC-01"
    assert r_active.json()["status"] == "Active"

    r_paused = client.post(
        "/rules",
        headers=admin_hdr,
        json={
            "code": "hr-01",
            "title": "Paused HR Rule",
            "category": "hr",
            "rule_text": "Paused policy guidance.",
            "keywords": [],
            "status": "Paused",
        },
    )
    assert r_paused.status_code == 201
    paused_id = r_paused.json()["id"]
    assert r_paused.json()["status"] == "Paused"

    # Admin sees both when include_inactive=true, only active when false
    assert len(client.get("/rules?include_inactive=true", headers=admin_hdr).json()) == 2
    assert len(client.get("/rules?include_inactive=false", headers=admin_hdr).json()) == 1

    # Reviewer only sees active regardless of include_inactive
    assert len(client.get("/rules?include_inactive=true", headers=rev_hdr).json()) == 1
    assert len(client.get("/rules?include_inactive=false", headers=rev_hdr).json()) == 1

    # Search endpoint works with category filter
    search_res = client.get("/rules/search?q=TLS%20encryption&category=security", headers=rev_hdr)
    assert search_res.status_code == 200
    assert len(search_res.json()) >= 1
    assert search_res.json()[0]["regCode"] == "SEC-01"

    # Update all fields on active rule
    upd = client.patch(
        f"/rules/{active_id}",
        headers=admin_hdr,
        json={
            "code": "sec-02",
            "title": "Updated TLS Rule",
            "category": "infosec",
            "tags": ["TLS", "Updated"],
            "status": "Paused",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["code"] == "SEC-02"
    assert upd.json()["title"] == "Updated TLS Rule"
    assert upd.json()["category"] == "infosec"
    assert upd.json()["tags"] == ["TLS", "Updated"]
    assert upd.json()["status"] == "Paused"

    # Update via is_active flag branch
    upd2 = client.patch(
        f"/rules/{active_id}",
        headers=admin_hdr,
        json={"is_active": True},
    )
    assert upd2.status_code == 200
    assert upd2.json()["status"] == "Active"

    # Toggle active -> paused -> active
    t1 = client.patch(f"/rules/{active_id}/toggle", headers=admin_hdr)
    assert t1.status_code == 200
    assert t1.json()["status"] == "Paused"

    # Delete (soft-deactivate)
    del_res = client.delete(f"/rules/{active_id}", headers=admin_hdr)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "Paused"

    # 404 cases for update / toggle / delete
    assert client.patch("/rules/missing-id", headers=admin_hdr, json={"title": "X"}).status_code == 404
    assert client.patch("/rules/missing-id/toggle", headers=admin_hdr).status_code == 404
    assert client.delete("/rules/missing-id", headers=admin_hdr).status_code == 404

    # Reviewer forbidden on mutations
    assert client.patch(f"/rules/{paused_id}", headers=rev_hdr, json={"title": "No"}).status_code == 403
    assert client.patch(f"/rules/{paused_id}/toggle", headers=rev_hdr).status_code == 403
    assert client.delete(f"/rules/{paused_id}", headers=rev_hdr).status_code == 403


def test_studio_full_crud_evaluation_authorization_and_errors(client, SessionLocal, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "fallback")
    _, owner_hdr = _auth_header(client, SessionLocal, role="reviewer")
    _, other_hdr = _auth_header(client, SessionLocal, role="reviewer")
    _, admin_hdr = _auth_header(client, SessionLocal, role="admin")

    # Seed a built-in (user_id=None) agent, rule, and doc
    db = SessionLocal()
    try:
        builtin_agent = StudioAgent(
            user_id=None,
            name="Built-in GDPR",
            source_doc_name="gdpr.txt",
            description="Built-in agent",
        )
        db.add(builtin_agent)
        db.flush()
        builtin_rule = StudioRule(
            user_id=None,
            agent_id=builtin_agent.id,
            agent_name=builtin_agent.name,
            title="Built-in Warning Rule",
            citation="GDPR-32",
            severity="warning",
            enabled=True,
            triggers=["http://", "legacy tls"],
            suggested_fix="Use TLS 1.3.",
            rationale="Transport security warning.",
        )
        builtin_doc = StudioDocument(
            user_id=None,
            name="Built-in Sample",
            tag="Starter",
            content="1. Transport: Service uses http:// endpoints.",
        )
        db.add_all([builtin_rule, builtin_doc])
        db.commit()
        builtin_agent_id = builtin_agent.id
        builtin_rule_id = builtin_rule.id
        builtin_doc_id = builtin_doc.id
    finally:
        db.close()

    # List agents/rules/documents returns built-in entries
    assert len(client.get("/studio/agents", headers=owner_hdr).json()) == 1
    assert len(client.get("/studio/rules", headers=owner_hdr).json()) == 1
    assert len(client.get("/studio/documents", headers=owner_hdr).json()) == 1

    # Build agent from policy doc
    build = client.post(
        "/studio/agents/from-document",
        headers=owner_hdr,
        json={
            "name": "Security Guard",
            "source_doc_name": "security_policy.txt",
            "raw_text": (
                "1. Confirmed data breaches must be reported within 24 hours.\n"
                "2. All customer endpoints must enforce TLS 1.3 encryption."
            ),
        },
    )
    assert build.status_code == 201
    agent_id = build.json()["agent"]["id"]
    assert len(build.json()["rules"]) == 2

    # List rules filtered by agent_id
    agent_rules = client.get(f"/studio/rules?agent_id={agent_id}", headers=owner_hdr).json()
    assert len(agent_rules) == 2

    # Create manual Studio rule
    created_rule = client.post(
        "/studio/rules",
        headers=owner_hdr,
        json={
            "title": "No Unapproved Vendors",
            "citation": "PROC-01",
            "severity": "violation",
            "enabled": True,
            "triggers": ["Unapproved Vendor", "  "],
            "suggestedFix": "Use an approved vendor.",
            "rationale": "Policy requirement.",
            "agentId": agent_id,
            "agentName": "Security Guard",
        },
    )
    assert created_rule.status_code == 201
    rule_id = created_rule.json()["id"]
    assert created_rule.json()["triggers"] == ["unapproved vendor"]

    # Update all fields on manual Studio rule
    upd_rule = client.patch(
        f"/studio/rules/{rule_id}",
        headers=owner_hdr,
        json={
            "title": "Strict Vendor Rule",
            "citation": "PROC-02",
            "severity": "warning",
            "enabled": True,
            "triggers": ["unapproved vendor", "single quote"],
            "suggestedFix": "Obtain three quotes from approved vendors.",
            "rationale": "Updated rationale.",
        },
    )
    assert upd_rule.status_code == 200
    assert upd_rule.json()["title"] == "Strict Vendor Rule"
    assert upd_rule.json()["severity"] == "warning"

    # Authorization checks (other reviewer cannot modify/delete owner's or built-in items)
    assert client.patch(f"/studio/rules/{rule_id}", headers=other_hdr, json={"enabled": False}).status_code == 403
    assert client.delete(f"/studio/rules/{rule_id}", headers=other_hdr).status_code == 403
    assert client.delete(f"/studio/agents/{agent_id}", headers=other_hdr).status_code == 403
    assert client.delete(f"/studio/agents/{builtin_agent_id}", headers=other_hdr).status_code == 403
    assert client.delete(f"/studio/rules/{builtin_rule_id}", headers=other_hdr).status_code == 403

    # 404 checks
    assert client.patch("/studio/rules/missing", headers=owner_hdr, json={"enabled": False}).status_code == 404
    assert client.delete("/studio/rules/missing", headers=owner_hdr).status_code == 404
    assert client.delete("/studio/agents/missing", headers=owner_hdr).status_code == 404

    # Synthesize rule via fallback
    synth = client.post(
        "/studio/rules/synthesize",
        headers=owner_hdr,
        json={"prompt": "Notify within 24 hours of a security breach"},
    )
    assert synth.status_code == 200
    assert synth.json()["citation"] == "GDPR Art. 33(1)"

    # Create Studio document + access checks on evaluate
    doc_res = client.post(
        "/studio/documents",
        headers=owner_hdr,
        json={
            "name": "Vendor Draft",
            "tag": "Draft",
            "content": "1. Vendor: Use an unapproved vendor.\n\n2. Transport: Use http:// API.",
        },
    )
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["id"]

    # Other reviewer forbidden from evaluating owner's doc; 404 for missing; 422 for blank
    assert client.post("/studio/evaluate", headers=other_hdr, json={"document_id": doc_id}).status_code == 403
    assert client.post("/studio/evaluate", headers=owner_hdr, json={"document_id": "missing"}).status_code == 404
    assert client.post("/studio/evaluate", headers=owner_hdr, json={"content": "   "}).status_code == 422

    # Evaluate owner doc across all active rules (matches warning rules)
    ev = client.post("/studio/evaluate", headers=owner_hdr, json={"document_id": doc_id})
    assert ev.status_code == 200
    assert ev.json()["warning_count"] == 2
    assert ev.json()["score"] < 100

    # Evaluate built-in doc with agent filter
    ev_builtin = client.post(
        "/studio/evaluate",
        headers=other_hdr,
        json={"document_id": builtin_doc_id, "agent_id": builtin_agent_id},
    )
    assert ev_builtin.status_code == 200
    assert ev_builtin.json()["warning_count"] == 1

    # Delete rule and agent (and admin can delete another user's agent? Yes!)
    assert client.delete(f"/studio/rules/{rule_id}", headers=owner_hdr).status_code == 204
    assert client.delete(f"/studio/agents/{agent_id}", headers=admin_hdr).status_code == 204

    # Logs recorded for owner's Studio actions
    logs = client.get("/studio/logs", headers=owner_hdr).json()
    assert len(logs) >= 4
    assert all("actor" in entry and "text" in entry for entry in logs)
