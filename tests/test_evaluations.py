from uuid import uuid4

from app.config import settings
from app.models import User
from app.security import hash_password


def _create_user(SessionLocal, email: str, password: str, role: str) -> User:
    db = SessionLocal()
    try:
        user = User(
            email=email,
            password_hash=hash_password(password),
            role=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def _login(client, email: str, password: str) -> str:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_end_to_end_evaluation_workflow_outcomes_and_permissions(
    client, SessionLocal, monkeypatch
):
    admin_email = f"e2e_adm_{uuid4().hex[:10]}@example.com"
    rev_a_email = f"e2e_reva_{uuid4().hex[:10]}@example.com"
    rev_b_email = f"e2e_revb_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    monkeypatch.setattr(settings, "llm_provider", "fallback")

    # 1. Register reviewer A via public /auth/register and create admin + reviewer B
    reg_res = client.post(
        "/auth/register",
        json={"email": rev_a_email, "password": password},
    )
    assert reg_res.status_code == 201
    _create_user(SessionLocal, admin_email, password, role="admin")
    _create_user(SessionLocal, rev_b_email, password, role="reviewer")

    # 2. Login as all three users
    admin_headers = {"Authorization": f"Bearer {_login(client, admin_email, password)}"}
    rev_a_headers = {"Authorization": f"Bearer {_login(client, rev_a_email, password)}"}
    rev_b_headers = {"Authorization": f"Bearer {_login(client, rev_b_email, password)}"}

    # 3. Admin creates an active compliance policy
    unique_cat = f"sec_{uuid4().hex[:6]}"
    pol_res = client.post(
        "/policies",
        headers=admin_headers,
        json={
            "name": "Data Privacy & Access Policy",
            "category": unique_cat,
            "version": "1.0",
            "chunk_size": 150,
            "content": (
                "# Section 1: Encryption\n"
                "Customer PII must be encrypted at rest with AES-256 and in transit over TLS 1.3.\n\n"
                "# Section 2: Authentication\n"
                "Production database access requires MFA and audit logging."
            ),
        },
    )
    assert pol_res.status_code == 201

    # 4. Reviewer A creates proposals for compliant, non_compliant, and needs_review
    p_comp = client.post(
        "/proposals",
        headers=rev_a_headers,
        json={
            "title": "Compliant Analytics Architecture",
            "raw_text": (
                "Customer PII is encrypted at rest using AES-256 and transmitted over TLS 1.3. "
                "Production database access enforces MFA and audit logging."
            ),
        },
    )
    assert p_comp.status_code == 201
    p_comp_id = p_comp.json()["id"]

    p_non = client.post(
        "/proposals",
        headers=rev_a_headers,
        json={
            "title": "Unencrypted Quick Export",
            "raw_text": (
                "Customer PII will be stored in plaintext without encryption. "
                "Engineers will connect to production without MFA."
            ),
        },
    )
    assert p_non.status_code == 201
    p_non_id = p_non.json()["id"]

    p_review = client.post(
        "/proposals",
        headers=rev_a_headers,
        json={
            "title": "Cafeteria Snack Vendor",
            "raw_text": "Supplying fresh fruit and bottled water for the breakroom.",
        },
    )
    assert p_review.status_code == 201
    p_review_id = p_review.json()["id"]

    # 5. Retrieve matching policies for non-compliant proposal
    match_res = client.get(
        f"/proposals/{p_non_id}/matches?category={unique_cat}",
        headers=rev_a_headers,
    )
    assert match_res.status_code == 200
    assert len(match_res.json()["matches"]) >= 1

    # 6. Evaluate all three proposals via POST /proposals/{id}/evaluate
    eval_comp = client.post(
        f"/proposals/{p_comp_id}/evaluate",
        headers=rev_a_headers,
        json={"top_k": 5, "category": unique_cat},
    )
    assert eval_comp.status_code == 201
    ev_comp_data = eval_comp.json()
    assert ev_comp_data["status"] == "completed"
    assert ev_comp_data["result"] == "compliant"
    assert ev_comp_data["violation_count"] == 0
    assert len(ev_comp_data["reasoning_steps"]) >= 3

    eval_non = client.post(
        f"/proposals/{p_non_id}/evaluate",
        headers=rev_a_headers,
        json={"top_k": 5, "category": unique_cat},
    )
    assert eval_non.status_code == 201
    ev_non_data = eval_non.json()
    assert ev_non_data["status"] == "completed"
    assert ev_non_data["result"] == "non_compliant"
    assert ev_non_data["violation_count"] >= 1
    assert ev_non_data["violations"][0]["policy_name"] == "Data Privacy & Access Policy"
    assert ev_non_data["violations"][0]["recommendation"]
    assert [s["step_order"] for s in ev_non_data["reasoning_steps"]] == list(
        range(1, len(ev_non_data["reasoning_steps"]) + 1)
    )

    # Also test calling evaluate with NO JSON body at all
    eval_rev = client.post(
        f"/proposals/{p_review_id}/evaluate",
        headers=rev_a_headers,
    )
    assert eval_rev.status_code == 201
    ev_rev_data = eval_rev.json()
    assert ev_rev_data["status"] == "completed"
    assert ev_rev_data["result"] == "out_of_scope"
    assert ev_rev_data["compliance_score"] is None

    # 7. View evaluation history & detail endpoints
    hist_res = client.get("/evaluations", headers=rev_a_headers)
    assert hist_res.status_code == 200
    hist_ids = {item["id"] for item in hist_res.json()}
    assert {ev_comp_data["id"], ev_non_data["id"], ev_rev_data["id"]}.issubset(
        hist_ids
    )

    # Filter by result
    non_only = client.get(
        f"/evaluations?proposal_id={p_non_id}&result=non_compliant",
        headers=rev_a_headers,
    )
    assert non_only.status_code == 200
    assert len(non_only.json()) == 1
    assert non_only.json()[0]["id"] == ev_non_data["id"]

    # Detail endpoint
    detail_res = client.get(
        f"/evaluations/{ev_non_data['id']}",
        headers=rev_a_headers,
    )
    assert detail_res.status_code == 200
    assert detail_res.json()["proposal_title"] == "Unencrypted Quick Export"
    assert len(detail_res.json()["violations"]) == ev_non_data["violation_count"]

    # 8. Auth, permission, missing record, and invalid request tests
    assert client.post(f"/proposals/{p_comp_id}/evaluate").status_code == 401
    assert client.get("/evaluations").status_code == 401
    assert client.get(f"/evaluations/{ev_non_data['id']}").status_code == 401

    # Reviewer B cannot evaluate Reviewer A's proposal or view Reviewer A's evaluations
    assert (
        client.post(
            f"/proposals/{p_comp_id}/evaluate", headers=rev_b_headers
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/evaluations/{ev_non_data['id']}", headers=rev_b_headers
        ).status_code
        == 403
    )
    rev_b_hist = client.get("/evaluations", headers=rev_b_headers)
    assert rev_b_hist.status_code == 200
    assert ev_non_data["id"] not in {e["id"] for e in rev_b_hist.json()}

    # Admin can view all evaluations
    admin_detail = client.get(
        f"/evaluations/{ev_non_data['id']}", headers=admin_headers
    )
    assert admin_detail.status_code == 200

    # Missing proposal / missing evaluation -> 404
    assert (
        client.post(
            "/proposals/00000000-0000-0000-0000-000000000000/evaluate",
            headers=rev_a_headers,
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/evaluations/00000000-0000-0000-0000-000000000000",
            headers=rev_a_headers,
        ).status_code
        == 404
    )

    # Invalid evaluate options -> 422
    assert (
        client.post(
            f"/proposals/{p_comp_id}/evaluate",
            headers=rev_a_headers,
            json={"top_k": 0},
        ).status_code
        == 422
    )


def test_needs_review_and_out_of_scope_never_approved_or_compliant(
    client, SessionLocal, monkeypatch
):
    """Task 1 regression: needs_review, out_of_scope, and failed must have score=None
    and never show 'Approved' in /audit-logs or count toward dashboard compliance_rate.
    """
    admin_email = f"t1_adm_{uuid4().hex[:8]}@example.com"
    rev_email = f"t1_rev_{uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"
    monkeypatch.setattr(settings, "llm_provider", "fallback")

    _create_user(SessionLocal, admin_email, password, role="admin")
    _create_user(SessionLocal, rev_email, password, role="reviewer")
    adm_hdr = {"Authorization": f"Bearer {_login(client, admin_email, password)}"}
    rev_hdr = {"Authorization": f"Bearer {_login(client, rev_email, password)}"}

    # 1. No active policies -> out_of_scope with compliance_score=None
    ev_no_pol = client.post(
        "/api/proposals/evaluate",
        headers=rev_hdr,
        json={"title": "No Policy Proposal", "raw_text": "All data is encrypted."},
    )
    assert ev_no_pol.status_code == 201
    assert ev_no_pol.json()["result"] == "out_of_scope"
    assert ev_no_pol.json()["compliance_score"] is None

    # Audit log & dashboard with ONLY out_of_scope
    audit_1 = client.get("/api/audit-logs", headers=rev_hdr).json()
    assert len(audit_1) == 1
    assert audit_1[0]["status"] == "Out of Scope"
    assert audit_1[0]["status"] != "Approved"
    assert audit_1[0]["score"] is None

    dash_1 = client.get("/api/dashboard/summary", headers=rev_hdr).json()
    assert dash_1["compliance_rate"] == 0.0

    # 2. Add active security policy, then submit ambiguous TBD draft -> needs_review
    pol = client.post(
        "/api/policies",
        headers=adm_hdr,
        json={
            "name": "Encryption Policy",
            "category": "security",
            "content": "Customer PII must be encrypted at rest using AES-256 and TLS 1.3.",
        },
    )
    assert pol.status_code == 201

    ev_ambig = client.post(
        "/api/proposals/evaluate",
        headers=rev_hdr,
        json={
            "title": "TBD Encryption Draft",
            "raw_text": "Customer PII encryption with AES-256 and TLS 1.3 is TBD and pending review.",
        },
    )
    assert ev_ambig.status_code == 201
    assert ev_ambig.json()["result"] == "needs_review"
    assert ev_ambig.json()["compliance_score"] is None

    # 3. Unrelated proposal with active policy present -> out_of_scope
    ev_unrelated = client.post(
        "/api/proposals/evaluate",
        headers=rev_hdr,
        json={
            "title": "Office Catering Menu",
            "raw_text": "Weekly vegetarian sandwiches and coffee bean delivery schedule.",
        },
    )
    assert ev_unrelated.status_code == 201
    assert ev_unrelated.json()["result"] == "out_of_scope"
    assert ev_unrelated.json()["compliance_score"] is None

    # Still 0 compliant out of 3 evaluations -> compliance_rate must be 0.0
    dash_3 = client.get("/api/dashboard/summary", headers=rev_hdr).json()
    assert dash_3["proposals_reviewed"] == 3
    assert dash_3["compliance_rate"] == 0.0
    assert dash_3["trend_data"] == []

    # /evaluations summary also returns compliance_score=None for all three
    evals_list = client.get("/api/evaluations", headers=rev_hdr).json()
    assert all(e["compliance_score"] is None for e in evals_list)

    # /evaluations/{id}/report returns complianceScore=None
    report_ambig = client.get(
        f"/api/evaluations/{ev_ambig.json()['id']}/report", headers=rev_hdr
    ).json()
    assert report_ambig["complianceScore"] is None

    # 4. Now add 1 truly compliant proposal -> exactly 1/4 (25.0%) compliant
    ev_comp = client.post(
        "/api/proposals/evaluate",
        headers=rev_hdr,
        json={
            "title": "Compliant Vault",
            "raw_text": "Customer PII is encrypted at rest using AES-256 and in transit using TLS 1.3.",
        },
    )
    assert ev_comp.status_code == 201
    assert ev_comp.json()["result"] == "compliant"
    assert ev_comp.json()["compliance_score"] is not None

    audit_all = client.get("/api/audit-logs", headers=rev_hdr).json()
    status_by_title = {r["title"]: (r["status"], r["score"]) for r in audit_all}
    assert status_by_title["No Policy Proposal"] == ("Out of Scope", None)
    assert status_by_title["Office Catering Menu"] == ("Out of Scope", None)
    assert status_by_title["TBD Encryption Draft"] == ("Needs Review", None)
    assert status_by_title["Compliant Vault"][0] == "Approved"
    assert status_by_title["Compliant Vault"][1] is not None

    dash_4 = client.get("/api/dashboard/summary", headers=rev_hdr).json()
    assert dash_4["proposals_reviewed"] == 4
    assert dash_4["compliance_rate"] == 25.0
    assert len(dash_4["trend_data"]) == 1

    # 5. Also verify a failed evaluation has score=None and status='Failed'
    from app.agents.compliance_agent import run_compliance_evaluation
    from app.models import Proposal

    db = SessionLocal()
    try:
        owner = db.query(User).filter(User.email == rev_email).first()
        empty_prop = Proposal(user_id=owner.id, title="Empty Failed Prop", raw_text="   ")
        db.add(empty_prop)
        db.flush()
        out_fail = run_compliance_evaluation(db=db, proposal=empty_prop)
        assert out_fail.evaluation.status == "failed"
        assert out_fail.evaluation.result is None
        assert out_fail.evaluation.compliance_score is None
    finally:
        db.close()

    audit_5 = client.get("/api/audit-logs", headers=rev_hdr).json()
    fail_row = next(r for r in audit_5 if r["title"] == "Empty Failed Prop")
    assert fail_row["status"] == "Failed"
    assert fail_row["score"] is None

    dash_5 = client.get("/api/dashboard/summary", headers=rev_hdr).json()
    assert dash_5["proposals_reviewed"] == 5
    assert dash_5["compliance_rate"] == 20.0


def test_multi_violation_clause_fixes_and_reasoning_consistency(
    client, SessionLocal, monkeypatch
):
    """Regression: live Gemini 4-violation procurement evaluation must map every fix to its
    clause and keep reasoning_steps verdicts, confidences, and RAG refs accurate.
    """
    import json
    from app.models import PolicyChunk
    from scripts.seed_kb import seed_procurement_kb

    rev_email = f"mv_rev_{uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"
    _create_user(SessionLocal, rev_email, password, role="reviewer")
    rev_hdr = {"Authorization": f"Bearer {_login(client, rev_email, password)}"}

    db = SessionLocal()
    try:
        seed_procurement_kb(db)
        chunks_by_ref = {c.section_ref: c for c in db.query(PolicyChunk).all()}
    finally:
        db.close()

    r01 = chunks_by_ref["Corporate Policy 1.1 (R-01)"]
    r02 = chunks_by_ref["Corporate Policy 1.2 (R-02)"]
    r06 = chunks_by_ref["Corporate Policy 2.3 (R-06)"]
    r09 = chunks_by_ref["Corporate Policy 3.3 (R-09)"]

    fake_llm_json = {
        "result": "non_compliant",
        "summary": "The server purchase proposal violates multiple corporate policy rules.",
        "violations": [
            {
                "policy_chunk_id": r02.id,
                "severity": "high",
                "description": "The purchase is valued at $60,000, which exceeds $50,000, but fails to follow a formal competitive tender.",
                "recommendation": "Initiate a formal competitive tender process for purchases exceeding $50,000.",
            },
            {
                "policy_chunk_id": r01.id,
                "severity": "high",
                "description": "The purchase is above $10,000 but only provides one quote instead of at least three written quotes.",
                "recommendation": "Obtain at least three written quotes from different vendors.",
            },
            {
                "policy_chunk_id": r09.id,
                "severity": "medium",
                "description": "The contract requires a 50% advance payment, which exceeds the maximum allowable 30% advance.",
                "recommendation": "Negotiate the advance payment terms to be no more than 30% of contract value.",
            },
            {
                "policy_chunk_id": r06.id,
                "severity": "critical",
                "description": "The person who requests the purchase is also set as the only approver, violating segregation.",
                "recommendation": "Ensure an independent approver reviews and approves the purchase.",
            },
        ],
        "reasoning": [
            "Checked proposal amount ($60,000) against the quote and tender thresholds.",
            "Identified violation of Corporate Policy 1.1 (R-01) due to single quote instead of three.",
            "Identified violation of Corporate Policy 1.2 (R-02) due to lack of formal competitive tender.",
            "Checked advance payment percentage (50%) against Corporate Policy 3.3 (R-09) limit of 30%.",
            "Checked approval structure against Corporate Policy 2.3 (R-06) requiring distinct requesters and approvers.",
        ],
    }

    class _FakeGeminiResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(fake_llm_json)}]}}
                ]
            }

    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "AIzaFakeMultiViolKey12345")
    monkeypatch.setattr(settings, "llm_model", "gemini-3.5-flash-lite")
    monkeypatch.setattr(
        "app.agents.compliance_agent.httpx.post", lambda *a, **kw: _FakeGeminiResp()
    )

    res = client.post(
        "/api/proposals/evaluate",
        headers=rev_hdr,
        json={
            "title": "Server purchase",
            "category": "procurement",
            "top_k": 5,
            "raw_text": (
                "We will buy servers worth $60,000 from a single vendor with only one quote. "
                "The requester will also be the only approver. "
                "50% of the payment will be made in advance."
            ),
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()

    # 1. Final result, score and all 4 violations preserved
    assert body["result"] == "non_compliant"
    assert body["compliance_score"] is not None and body["compliance_score"] < 70
    assert body["violation_count"] == 4
    assert len(body["violations"]) == 4

    # 2. All 3 sentences split into distinct clauses & all 4 fixes mapped
    clauses_by_id = {c["id"]: c for c in body["clauses"]}
    assert set(clauses_by_id.keys()) == {"cl-1", "cl-2", "cl-3"}

    all_mapped_viol_ids = {
        vid for c in body["clauses"] for vid in c["violationIds"]
    }
    assert all_mapped_viol_ids == {v["id"] for v in body["violations"]}

    all_fixes = [f for c in body["clauses"] for f in c["suggestedFixes"]]
    assert len(all_fixes) == 4
    assert len(clauses_by_id["cl-1"]["violationIds"]) == 2  # R-01 + R-02
    assert len(clauses_by_id["cl-2"]["violationIds"]) == 1  # R-06
    assert len(clauses_by_id["cl-3"]["violationIds"]) == 1  # R-09
    assert clauses_by_id["cl-1"]["status"] == "violation"
    assert clauses_by_id["cl-2"]["status"] == "violation"
    assert clauses_by_id["cl-3"]["status"] == "warning"

    # 3. Reasoning steps are consistent (no false 'compliant', no hardcoded 98.0, distinct refs)
    steps = body["reasoning_steps"]
    assert all(s["verdict"] != "compliant" for s in steps)

    input_step = next(s for s in steps if s["step_type"] == "input_validation")
    assert input_step["verdict"] == "info"
    assert input_step["confidence"] is None
    assert input_step["retrieved_doc"] is None
    assert input_step["rag_passage"] is None

    retrieval_step = next(s for s in steps if s["step_type"] == "policy_retrieval")
    assert retrieval_step["verdict"] == "info"
    assert retrieval_step["confidence"] is None
    assert "Corporate Policy (Corporate Policy" not in (retrieval_step["rag_passage"] or "")

    summary_step = next(s for s in steps if s["step_type"] == "decision_summary")
    assert summary_step["verdict"] == "violation"
    assert summary_step["confidence"] is not None

    llm_steps = [s for s in steps if s["step_type"] == "llm_evaluation"]
    by_rule = {}
    for code in ("R-01", "R-02", "R-06", "R-09"):
        st = next(s for s in llm_steps if code in s["content"])
        by_rule[code] = st
        assert st["retrieved_doc"] is not None
        assert code in st["retrieved_doc"]
        assert "Corporate Policy (Corporate Policy" not in st["retrieved_doc"]
        assert st["violation_id"] is not None
        assert st["rag_passage"] is not None
        assert st["confidence"] != 98.0

    assert by_rule["R-01"]["verdict"] == "violation"
    assert by_rule["R-02"]["verdict"] == "violation"
    assert by_rule["R-06"]["verdict"] == "violation"
    assert by_rule["R-09"]["verdict"] == "warning"
    assert by_rule["R-01"]["rag_passage"] == r01.content
    assert by_rule["R-02"]["rag_passage"] == r02.content
    assert by_rule["R-06"]["rag_passage"] == r06.content
    assert by_rule["R-09"]["rag_passage"] == r09.content

