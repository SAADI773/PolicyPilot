"""End-to-end tests for frontend-aligned /api/* endpoints using the shared isolated SQLite fixture."""

from uuid import uuid4

from app.config import settings
from app.models import User
from app.security import hash_password


def test_full_frontend_alignment_flow(client, isolated_db, monkeypatch):
    # Force deterministic fallback mode so tests run offline with zero API keys
    monkeypatch.setattr(settings, "llm_provider", "fallback")

    # 1. Health check on both legacy and /api prefixes
    assert client.get("/health").status_code == 200
    assert client.get("/api/health").json() == {"status": "ok", "database": "connected"}

    # 2. Register reviewer & seed admin
    rev_email = f"rev_{uuid4().hex[:8]}@example.com"
    adm_email = f"adm_{uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"

    reg = client.post(
        "/api/auth/register",
        json={
            "email": rev_email,
            "password": password,
            "full_name": "Muntaha Reviewer",
            "organization": "PolicyPilot QA",
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["full_name"] == "Muntaha Reviewer"

    db = isolated_db()
    try:
        db.add(
            User(
                email=adm_email,
                password_hash=hash_password(password),
                role="admin",
                full_name="Admin Lead",
                organization="PolicyPilot HQ",
            )
        )
        db.commit()
    finally:
        db.close()

    rev_tok = client.post("/api/auth/login", json={"email": rev_email, "password": password}).json()["access_token"]
    adm_tok = client.post("/api/auth/login", json={"email": adm_email, "password": password}).json()["access_token"]
    rev_hdr = {"Authorization": f"Bearer {rev_tok}"}
    adm_hdr = {"Authorization": f"Bearer {adm_tok}"}

    # 3. Account & Usage
    acc = client.get("/api/account", headers=rev_hdr)
    assert acc.status_code == 200
    assert acc.json()["fullName"] == "Muntaha Reviewer"

    upd_acc = client.patch(
        "/api/account",
        headers=rev_hdr,
        json={"fullName": "Muntaha Compliance Lead", "organization": "Acme Legal"},
    )
    assert upd_acc.status_code == 200
    assert upd_acc.json()["fullName"] == "Muntaha Compliance Lead"
    assert upd_acc.json()["organization"] == "Acme Legal"

    # 4. Rules (Admin create/toggle, Reviewer list & semantic search)
    rule_res = client.post(
        "/api/rules",
        headers=adm_hdr,
        json={
            "code": "SOC2-CC6",
            "title": "Encryption & Safe AI Endpoints",
            "category": "Information Security",
            "rule_text": "All customer PII must be encrypted with AES-256 and never stored in plaintext or sent to public AI tools.",
            "keywords": ["plaintext", "unencrypted", "public ai"],
            "compliant_template": "Customer PII shall be encrypted with AES-256 and processed only on Enterprise ZDR endpoints.",
            "rationale": "Prevents exposure of sensitive customer data.",
            "tags": ["Security", "SOC 2"],
            "status": "Active",
        },
    )
    assert rule_res.status_code == 201, rule_res.text
    rule_id = rule_res.json()["id"]
    assert rule_res.json()["status"] == "Active"

    rules_list = client.get("/api/rules", headers=rev_hdr)
    assert rules_list.status_code == 200
    assert any(r["id"] == rule_id for r in rules_list.json())

    # Semantic search on both /api/policies/search and /api/rules/search
    search_res = client.get("/api/policies/search?q=encryption+AES-256+plaintext", headers=rev_hdr)
    assert search_res.status_code == 200
    assert len(search_res.json()) >= 1
    assert search_res.json()[0]["regCode"] == "SOC2-CC6"

    # Toggle rule off and back on
    t_off = client.patch(f"/api/rules/{rule_id}/toggle", headers=adm_hdr)
    assert t_off.status_code == 200 and t_off.json()["status"] == "Paused"
    t_on = client.patch(f"/api/rules/{rule_id}/toggle", headers=adm_hdr)
    assert t_on.status_code == 200 and t_on.json()["status"] == "Active"

    # 5. AI Draft proposal from prompt
    draft_res = client.post(
        "/api/proposals/draft",
        headers=rev_hdr,
        json={"prompt": "Draft a HIPAA clinical AI triage and patient data policy"},
    )
    assert draft_res.status_code == 201, draft_res.text
    draft_data = draft_res.json()
    assert draft_data["proposal_id"]
    assert len(draft_data["clauses"]) >= 3

    # 6. Inline evaluate proposal (single-call frontend contract)
    eval_res = client.post(
        "/api/proposals/evaluate",
        headers=rev_hdr,
        json={
            "title": "Vendor DPA Draft",
            "counterparty": "CloudPulse Inc.",
            "raw_text": (
                "1. Scope: Vendor processes analytics telemetry on documented instructions.\n\n"
                "2. Storage: Customer PII may be stored in plaintext without encryption for rapid debugging."
            ),
        },
    )
    assert eval_res.status_code == 201, eval_res.text
    ev = eval_res.json()
    assert ev["result"] == "non_compliant"
    assert 0 <= ev["compliance_score"] <= 100
    assert ev["verification_hash"].startswith("0x")
    assert len(ev["clauses"]) == 2
    assert len(ev["agent_messages"]) >= 2
    assert len(ev["violations"]) >= 1
    viol = ev["violations"][0]
    assert viol["status"] == "open"
    assert viol["ui_severity"] in {"violation", "warning"}
    assert viol["confidence"] > 0

    # 7. AI Clause Rewrite + Usage credit increment
    rewrite_res = client.post(
        "/api/proposals/rewrite",
        headers=rev_hdr,
        json={
            "clause_text": viol["original_text"] or "Customer PII may be stored in plaintext.",
            "violation_id": viol["id"],
        },
    )
    assert rewrite_res.status_code == 200, rewrite_res.text
    assert rewrite_res.json()["credits_used"] == 1
    assert len(rewrite_res.json()["rewritten_text"]) > 10

    # 8. Human-in-the-loop Violation Decision (edit -> revert -> accept-all)
    edit_res = client.patch(
        f"/api/violations/{viol['id']}",
        headers=rev_hdr,
        json={
            "status": "edited",
            "edited_text": "2. Storage: Customer PII shall be encrypted at rest using AES-256.",
            "decision_note": "Approved by InfoSec lead",
        },
    )
    assert edit_res.status_code == 200, edit_res.text
    assert edit_res.json()["violation"]["status"] == "edited"
    assert edit_res.json()["compliance_score"] >= ev["compliance_score"]

    revert_res = client.patch(
        f"/api/violations/{viol['id']}",
        headers=rev_hdr,
        json={"status": "open"},
    )
    assert revert_res.status_code == 200
    assert revert_res.json()["violation"]["status"] == "open"

    accept_all_res = client.post(f"/api/evaluations/{ev['id']}/accept-all", headers=rev_hdr)
    assert accept_all_res.status_code == 200
    assert accept_all_res.json()["result"] == "compliant"
    assert all(v["status"] == "accepted" for v in accept_all_res.json()["violations"])

    # 9. Compliance Proof Report + Audit Logs + Dashboard Summary + Usage
    report_res = client.get(f"/api/evaluations/{ev['id']}/report", headers=rev_hdr)
    assert report_res.status_code == 200
    assert report_res.json()["verificationHash"].startswith("0x")
    assert report_res.json()["finalDocument"]

    audit_res = client.get("/api/audit-logs", headers=rev_hdr)
    assert audit_res.status_code == 200
    assert len(audit_res.json()) >= 1

    dash_res = client.get("/api/dashboard/summary", headers=rev_hdr)
    assert dash_res.status_code == 200
    assert dash_res.json()["proposals_reviewed"] >= 1
    assert dash_res.json()["violations_caught"] >= 1

    usage_res = client.get("/api/usage", headers=rev_hdr)
    assert usage_res.status_code == 200
    metrics_by_id = {m["id"]: m for m in usage_res.json()["metrics"]}
    assert metrics_by_id["rewrites"]["used"] == 1
    assert metrics_by_id["rules"]["used"] >= 1

    # 10. 3-Step Studio (Agent from doc, synthesize rule, evaluate doc, logs)
    agent_res = client.post(
        "/api/studio/agents/from-document",
        headers=rev_hdr,
        json={
            "name": "Privacy Guard Agent",
            "source_doc_name": "Privacy_Playbook.txt",
            "raw_text": (
                "1. All confirmed data breaches must be reported within 24 hours.\n"
                "2. Employee calls must never be recorded without explicit consent."
            ),
        },
    )
    assert agent_res.status_code == 201, agent_res.text
    agent_id = agent_res.json()["agent"]["id"]
    assert len(agent_res.json()["rules"]) == 2

    synth_res = client.post(
        "/api/studio/rules/synthesize",
        headers=rev_hdr,
        json={"prompt": "Flag any clause allowing data retention beyond 30 days or AI model training"},
    )
    assert synth_res.status_code == 200, synth_res.text
    assert "CREATE_POLICY_RULE" in synth_res.json()["command"]

    studio_eval = client.post(
        "/api/studio/evaluate",
        headers=rev_hdr,
        json={
            "name": "Test_DPA.txt",
            "agent_id": agent_id,
            "content": (
                "1. Scope: Standard analytics delivery.\n\n"
                "2. Incident: Vendor notifies within 14 days of a confirmed breach."
            ),
        },
    )
    assert studio_eval.status_code == 200, studio_eval.text
    assert studio_eval.json()["violation_count"] == 1
    assert studio_eval.json()["score"] < 100

    logs_res = client.get("/api/studio/logs", headers=rev_hdr)
    assert logs_res.status_code == 200
    assert len(logs_res.json()) >= 3
