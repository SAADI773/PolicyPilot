"""Comprehensive tests for the complete reviewer workflow, audit history, and re-evaluation."""

import json
from uuid import uuid4

from app.config import settings
from app.models import Evaluation, PolicyChunk, Proposal, User, Violation, ViolationDecisionLog
from app.security import hash_password
from scripts.seed_kb import seed_procurement_kb


def _login(client, email: str, password: str) -> dict[str, str]:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_procurement_eval(client, SessionLocal, monkeypatch):
    pw = "StrongPassword123!"
    adm_email = f"rw_adm_{uuid4().hex[:8]}@example.com"
    own_email = f"rw_own_{uuid4().hex[:8]}@example.com"
    oth_email = f"rw_oth_{uuid4().hex[:8]}@example.com"

    db = SessionLocal()
    try:
        db.add_all([
            User(email=adm_email, password_hash=hash_password(pw), role="admin", full_name="Admin User"),
            User(email=own_email, password_hash=hash_password(pw), role="reviewer", full_name="Owner Reviewer"),
            User(email=oth_email, password_hash=hash_password(pw), role="reviewer", full_name="Other Reviewer"),
        ])
        db.commit()
        seed_procurement_kb(db)
        chunks_by_ref = {c.section_ref: c for c in db.query(PolicyChunk).all()}
        owner = db.query(User).filter(User.email == own_email).first()
        admin = db.query(User).filter(User.email == adm_email).first()
    finally:
        db.close()

    adm_hdr = _login(client, adm_email, pw)
    own_hdr = _login(client, own_email, pw)
    oth_hdr = _login(client, oth_email, pw)

    r01 = chunks_by_ref["Corporate Policy 1.1 (R-01)"]
    r06 = chunks_by_ref["Corporate Policy 2.3 (R-06)"]
    r09 = chunks_by_ref["Corporate Policy 3.3 (R-09)"]

    initial_llm = {
        "result": "non_compliant",
        "summary": "Three procurement violations found.",
        "violations": [
            {
                "policy_chunk_id": r01.id,
                "severity": "medium",
                "description": "Only one quote for $60,000 purchase instead of three written quotes.",
                "recommendation": "Obtain at least three written vendor quotes before award.",
            },
            {
                "policy_chunk_id": r06.id,
                "severity": "high",
                "description": "Requester is also the only approver.",
                "recommendation": "Assign an independent authorized approver separate from the requester.",
            },
            {
                "policy_chunk_id": r09.id,
                "severity": "medium",
                "description": "50% advance payment exceeds 30% limit.",
                "recommendation": "Cap advance payment at 30% of the contract value.",
            },
        ],
        "reasoning": [
            "Checked quotes against Corporate Policy 1.1 (R-01).",
            "Checked approver segregation against Corporate Policy 2.3 (R-06).",
            "Checked advance payment against Corporate Policy 3.3 (R-09).",
        ],
    }

    class _FakeResp:
        def __init__(self, data):
            self._data = data

        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(self._data)}]}}]}

    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "AIzaFakeWorkflowKey123456")
    monkeypatch.setattr(settings, "llm_model", "gemini-3.5-flash-lite")
    monkeypatch.setattr(
        "app.agents.compliance_agent.httpx.post",
        lambda *a, **kw: _FakeResp(initial_llm),
    )

    ev_res = client.post(
        "/api/proposals/evaluate",
        headers=own_hdr,
        json={
            "title": "Server purchase",
            "category": "procurement",
            "top_k": 10,
            "raw_text": (
                "We will buy servers worth $60,000 with only one quote. "
                "The requester will also be the only approver. "
                "50% of the payment will be made in advance."
            ),
        },
    )
    assert ev_res.status_code == 201, ev_res.text
    return adm_hdr, own_hdr, oth_hdr, owner, admin, ev_res.json(), _FakeResp


def test_decisions_reopen_scoring_original_preserved_and_audit_history(
    client, SessionLocal, monkeypatch
):
    adm_hdr, own_hdr, oth_hdr, owner, admin, ev, _ = _setup_procurement_eval(
        client, SessionLocal, monkeypatch
    )
    ev_id = ev["id"]
    orig_score = ev["compliance_score"]
    assert ev["original_result"] == "non_compliant"
    assert ev["original_score"] == orig_score
    assert ev["review_complete"] is False

    viols = {v["section_ref"]: v for v in ev["violations"]}
    v_r01 = viols["Corporate Policy 1.1 (R-01)"]
    v_r06 = viols["Corporate Policy 2.3 (R-06)"]
    v_r09 = viols["Corporate Policy 3.3 (R-09)"]

    # 1. Accept R-01 as owner
    r1 = client.patch(
        f"/api/violations/{v_r01['id']}",
        headers=own_hdr,
        json={"status": "accepted", "decision_note": "Will gather 3 quotes"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["violation"]["status"] == "accepted"
    assert d1["violation"]["reviewed_by"] == owner.id
    assert d1["violation"]["reviewed_by_email"] == owner.email
    assert d1["violation"]["reviewed_at"] is not None
    assert d1["compliance_score"] > orig_score
    assert d1["original_score"] == orig_score
    assert d1["original_result"] == "non_compliant"
    assert d1["review_complete"] is False

    # 2. Edit R-06 as admin
    custom_fix = "The CFO and an independent Finance Manager must approve this purchase."
    r2 = client.patch(
        f"/api/violations/{v_r06['id']}",
        headers=adm_hdr,
        json={"status": "edited", "edited_text": custom_fix, "decision_note": "Stricter control"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["violation"]["status"] == "edited"
    assert d2["violation"]["edited_text"] == custom_fix
    assert d2["violation"]["reviewed_by"] == admin.id
    assert d2["compliance_score"] > d1["compliance_score"]
    assert d2["review_complete"] is False

    # 3. Reject R-09 -> review_complete becomes True, result stays non_compliant
    r3 = client.patch(
        f"/api/violations/{v_r09['id']}",
        headers=own_hdr,
        json={"status": "rejected", "decision_note": "Vendor requires deposit"},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["violation"]["status"] == "rejected"
    assert d3["review_complete"] is True
    assert d3["result"] == "non_compliant"
    assert d3["compliance_score"] == d2["compliance_score"]  # rejected regains 0 points

    # 4. Reopen R-01 via status="reopen" -> score drops, review_complete becomes False
    r4 = client.patch(
        f"/api/violations/{v_r01['id']}",
        headers=own_hdr,
        json={"status": "reopen", "decision_note": "Re-checking quote policy"},
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["violation"]["status"] == "open"
    assert d4["violation"]["reviewed_by"] == owner.id
    assert d4["violation"]["reviewed_at"] is not None
    assert d4["compliance_score"] < d3["compliance_score"]
    assert d4["review_complete"] is False
    assert d4["result"] == "non_compliant"

    # 5. Accept R-01 and R-09 -> all accepted/edited -> result='compliant', original preserved
    assert client.patch(f"/api/violations/{v_r01['id']}", headers=own_hdr, json={"status": "accepted"}).status_code == 200
    r6 = client.patch(f"/api/violations/{v_r09['id']}", headers=own_hdr, json={"status": "accepted"})
    assert r6.status_code == 200
    assert r6.json()["review_complete"] is True
    assert r6.json()["result"] == "compliant"
    assert r6.json()["original_result"] == "non_compliant"
    assert r6.json()["original_score"] == orig_score

    # 6. Complete append-only audit history preserved (6 events)
    hist_res = client.get(f"/api/evaluations/{ev_id}/decisions", headers=own_hdr)
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert len(hist) == 6
    assert [h["action"] for h in hist] == [
        "accepted",
        "edited",
        "rejected",
        "reopened",
        "accepted",
        "accepted",
    ]
    assert hist[1]["reviewer_email"] == admin.email
    assert hist[3]["decision_note"] == "Re-checking quote policy"

    # Also embedded on GET /evaluations/{id}
    detail = client.get(f"/api/evaluations/{ev_id}", headers=own_hdr).json()
    assert len(detail["decision_history"]) == 6
    assert detail["original_result"] == "non_compliant"
    assert detail["original_score"] == orig_score
    assert detail["review_complete"] is True

    # 7. DB check: ViolationDecisionLog persisted
    db = SessionLocal()
    try:
        assert db.query(ViolationDecisionLog).filter(ViolationDecisionLog.evaluation_id == ev_id).count() == 6
        saved_v06 = db.query(Violation).filter(Violation.id == v_r06["id"]).first()
        assert saved_v06.reviewed_by == admin.id
        assert saved_v06.reviewed_at is not None
    finally:
        db.close()

    # Reopen again verifies result reverts from 'compliant' back to 'non_compliant'
    r_reopen = client.patch(f"/api/violations/{v_r09['id']}", headers=own_hdr, json={"status": "open"})
    assert r_reopen.status_code == 200
    assert r_reopen.json()["result"] == "non_compliant"
    assert r_reopen.json()["original_result"] == "non_compliant"
    assert r_reopen.json()["review_complete"] is False


def test_workflow_permissions_and_auth(client, SessionLocal, monkeypatch):
    adm_hdr, own_hdr, oth_hdr, _, _, ev, _ = _setup_procurement_eval(
        client, SessionLocal, monkeypatch
    )
    ev_id = ev["id"]
    viol_id = ev["violations"][0]["id"]

    # Unauthenticated -> 401
    assert client.patch(f"/api/violations/{viol_id}", json={"status": "accepted"}).status_code == 401
    assert client.get(f"/api/evaluations/{ev_id}/decisions").status_code == 401
    assert client.post(f"/api/evaluations/{ev_id}/accept-all").status_code == 401
    assert client.post(f"/api/evaluations/{ev_id}/reevaluate").status_code == 401

    # Non-owner reviewer -> 403
    assert client.patch(f"/api/violations/{viol_id}", headers=oth_hdr, json={"status": "accepted"}).status_code == 403
    assert client.get(f"/api/evaluations/{ev_id}/decisions", headers=oth_hdr).status_code == 403
    assert client.post(f"/api/evaluations/{ev_id}/accept-all", headers=oth_hdr).status_code == 403
    assert client.post(f"/api/evaluations/{ev_id}/reevaluate", headers=oth_hdr).status_code == 403

    # Missing ID -> 404
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.patch(f"/api/violations/{missing}", headers=own_hdr, json={"status": "accepted"}).status_code == 404
    assert client.get(f"/api/evaluations/{missing}/decisions", headers=own_hdr).status_code == 404
    assert client.post(f"/api/evaluations/{missing}/reevaluate", headers=own_hdr).status_code == 404

    # Admin can accept-all and view decision history
    assert client.post(f"/api/evaluations/{ev_id}/accept-all", headers=adm_hdr).status_code == 200
    assert len(client.get(f"/api/evaluations/{ev_id}/decisions", headers=adm_hdr).json()) == 3


def test_reevaluate_creates_new_proposal_and_preserves_original(
    client, SessionLocal, monkeypatch
):
    _, own_hdr, _, _, _, orig_ev, FakeResp = _setup_procurement_eval(
        client, SessionLocal, monkeypatch
    )
    orig_ev_id = orig_ev["id"]
    orig_prop_id = orig_ev["proposal_id"]
    orig_score = orig_ev["compliance_score"]

    viols = {v["section_ref"]: v for v in orig_ev["violations"]}
    # Accept R-01, edit R-06, reject R-09
    assert client.patch(f"/api/violations/{viols['Corporate Policy 1.1 (R-01)']['id']}", headers=own_hdr, json={"status": "accepted"}).status_code == 200
    custom_r06 = "An independent Finance Manager will approve this purchase instead of the requester."
    assert client.patch(f"/api/violations/{viols['Corporate Policy 2.3 (R-06)']['id']}", headers=own_hdr, json={"status": "edited", "edited_text": custom_r06}).status_code == 200
    assert client.patch(f"/api/violations/{viols['Corporate Policy 3.3 (R-09)']['id']}", headers=own_hdr, json={"status": "rejected", "decision_note": "Exception requested"}).status_code == 200

    # Mock fresh Gemini call on re-evaluation and capture submitted proposal text
    captured_payloads: list[dict] = []

    def fake_gemini_reeval(url, *args, **kwargs):
        captured_payloads.append(kwargs.get("json") or {})
        return FakeResp(
            {
                "result": "compliant",
                "summary": "Revised proposal resolves the accepted and edited procurement issues.",
                "violations": [],
                "reasoning": ["Verified revised quote and independent approver wording."],
            }
        )

    monkeypatch.setattr("app.agents.compliance_agent.httpx.post", fake_gemini_reeval)

    reeval_res = client.post(
        f"/api/evaluations/{orig_ev_id}/reevaluate",
        headers=own_hdr,
        json={"category": "procurement", "top_k": 5, "notes": "Round 2 review"},
    )
    assert reeval_res.status_code == 201, reeval_res.text
    new_ev = reeval_res.json()

    # New evaluation + new proposal created and linked
    assert new_ev["id"] != orig_ev_id
    assert new_ev["proposal_id"] != orig_prop_id
    assert new_ev["parent_evaluation_id"] == orig_ev_id
    assert new_ev["result"] == "compliant"
    assert new_ev["original_result"] == "compliant"
    assert new_ev["compliance_score"] == 100
    assert new_ev["model_name"] == "gemini-3.5-flash-lite"
    assert len(captured_payloads) == 1

    # Verify revised proposal text applied accepted R-01 + edited R-06 and kept rejected R-09
    db = SessionLocal()
    try:
        orig_prop = db.query(Proposal).filter(Proposal.id == orig_prop_id).first()
        new_prop = db.query(Proposal).filter(Proposal.id == new_ev["proposal_id"]).first()
        saved_orig_ev = db.query(Evaluation).filter(Evaluation.id == orig_ev_id).first()

        assert "only one quote" in (orig_prop.raw_text or "")
        assert "Obtain at least three written vendor quotes before award." in (new_prop.raw_text or "")
        assert custom_r06 in (new_prop.raw_text or "")
        assert "50% of the payment will be made in advance." in (new_prop.raw_text or "")
        assert new_prop.structured_data["source_type"] == "reevaluation"
        assert new_prop.structured_data["parent_proposal_id"] == orig_prop_id
        assert new_prop.structured_data["parent_evaluation_id"] == orig_ev_id
        assert new_prop.structured_data["accepted_fixes"] == 1
        assert new_prop.structured_data["edited_fixes"] == 1
        assert new_prop.structured_data["rejected_fixes"] == 1

        # Original AI evaluation remains preserved
        assert saved_orig_ev.original_result == "non_compliant"
        assert saved_orig_ev.original_score == orig_score
        assert saved_orig_ev.review_complete is True
    finally:
        db.close()

    # Failed evaluation cannot be re-evaluated -> 400
    db = SessionLocal()
    try:
        failed_ev = Evaluation(
            proposal_id=orig_prop_id,
            status="failed",
            result=None,
            compliance_score=None,
        )
        db.add(failed_ev)
        db.commit()
        failed_id = failed_ev.id
    finally:
        db.close()

    bad_reeval = client.post(f"/api/evaluations/{failed_id}/reevaluate", headers=own_hdr)
    assert bad_reeval.status_code == 400
