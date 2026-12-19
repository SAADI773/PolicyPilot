from uuid import uuid4

from app.models import User
from app.security import hash_password
from app.services.retrieval import retrieve_relevant_chunks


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


def test_policy_retrieval_ranking_active_filtering_and_limits(client, SessionLocal):
    admin_email = f"ret_adm_{uuid4().hex[:10]}@example.com"
    rev_a_email = f"ret_reva_{uuid4().hex[:10]}@example.com"
    rev_b_email = f"ret_revb_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    _create_user(SessionLocal, admin_email, password, role="admin")
    _create_user(SessionLocal, rev_a_email, password, role="reviewer")
    _create_user(SessionLocal, rev_b_email, password, role="reviewer")

    admin_headers = {"Authorization": f"Bearer {_login(client, admin_email, password)}"}
    rev_a_headers = {"Authorization": f"Bearer {_login(client, rev_a_email, password)}"}
    rev_b_headers = {"Authorization": f"Bearer {_login(client, rev_b_email, password)}"}

    # 1. Create active security policy with two distinct sections
    sec_res = client.post(
        "/policies",
        headers=admin_headers,
        json={
            "name": "Cloud Security Policy",
            "category": "security",
            "version": "1.0",
            "chunk_size": 150,
            "content": (
                "# Section 1: Encryption Standards\n"
                "Customer PII and analytics logs must be encrypted at rest using AES-256 and TLS 1.3.\n\n"
                "# Section 2: Database Access\n"
                "Production database access requires multi-factor authentication and quarterly audits."
            ),
        },
    )
    assert sec_res.status_code == 201
    sec_policy_id = sec_res.json()["id"]

    # 2. Create active HR travel policy (unrelated to encryption/PII)
    hr_res = client.post(
        "/policies",
        headers=admin_headers,
        json={
            "name": "Travel Expense Policy",
            "category": "hr",
            "version": "1.0",
            "content": (
                "# Section 1: Flights and Hotels\n"
                "Employees must submit hotel receipts and economy flight invoices within 14 days."
            ),
        },
    )
    assert hr_res.status_code == 201
    hr_policy_id = hr_res.json()["id"]

    # 3. Create inactive policy with heavy keyword overlap (must be excluded!)
    inactive_res = client.post(
        "/policies",
        headers=admin_headers,
        json={
            "name": "Deprecated Encryption Policy",
            "category": "security",
            "version": "0.9",
            "is_active": False,
            "content": (
                "# Section 1: Legacy PII Rules\n"
                "Customer PII and analytics logs encrypted with AES-256 and TLS 1.3."
            ),
        },
    )
    assert inactive_res.status_code == 201
    inactive_policy_id = inactive_res.json()["id"]

    # 4. Reviewer A submits a security-related proposal
    prop_res = client.post(
        "/proposals",
        headers=rev_a_headers,
        json={
            "title": "Customer PII Analytics Pipeline",
            "raw_text": (
                "This proposal stores customer PII and analytics logs in cloud storage "
                "encrypted with AES-256 and transmitted over TLS 1.3."
            ),
        },
    )
    assert prop_res.status_code == 201
    proposal_id = prop_res.json()["id"]

    # 5. Permissions on /proposals/{id}/matches
    assert client.get(f"/proposals/{proposal_id}/matches").status_code == 401
    assert (
        client.get(
            f"/proposals/{proposal_id}/matches", headers=rev_b_headers
        ).status_code
        == 403
    )

    # 6. Retrieve matches via endpoint
    match_res = client.get(
        f"/proposals/{proposal_id}/matches?top_k=5",
        headers=rev_a_headers,
    )
    assert match_res.status_code == 200
    data = match_res.json()
    assert data["proposal_id"] == proposal_id
    assert data["total_active_chunks_searched"] >= 3
    assert len(data["matches"]) >= 1

    # Top match must be Cloud Security Policy - Encryption Standards
    top_match = data["matches"][0]
    assert top_match["policy_id"] == sec_policy_id
    assert top_match["policy_name"] == "Cloud Security Policy"
    assert top_match["section_ref"] == "Section 1: Encryption Standards"
    assert top_match["score"] > 0.1
    assert "pii" in top_match["matched_terms"]

    # Inactive policy must NEVER appear in matches
    returned_policy_ids = {m["policy_id"] for m in data["matches"]}
    assert inactive_policy_id not in returned_policy_ids
    assert hr_policy_id not in returned_policy_ids

    # 7. Configurable top_k limit works
    limited_res = client.get(
        f"/proposals/{proposal_id}/matches?top_k=1",
        headers=rev_a_headers,
    )
    assert limited_res.status_code == 200
    assert len(limited_res.json()["matches"]) == 1

    # 8. Direct service call for an HR travel proposal ranks Travel Expense Policy #1
    db = SessionLocal()
    try:
        hr_retrieval = retrieve_relevant_chunks(
            db=db,
            query_text="Reimbursement request for economy flight invoices and hotel receipts.",
            top_k=3,
        )
        assert len(hr_retrieval.matches) >= 1
        assert hr_retrieval.matches[0].policy_id == hr_policy_id
        assert hr_retrieval.matches[0].section_ref == "Section 1: Flights and Hotels"
    finally:
        db.close()


def test_seeded_procurement_evaluation_retrieval_and_category_handling(
    client, SessionLocal, monkeypatch
):
    """Regression: active procurement chunks shown by GET /rules must be retrieved by evaluate."""
    from app.config import settings
    from scripts.seed_kb import seed_procurement_kb

    monkeypatch.setattr(settings, "llm_provider", "fallback")

    rev_email = f"proc_rev_{uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"
    _create_user(SessionLocal, rev_email, password, role="reviewer")
    headers = {"Authorization": f"Bearer {_login(client, rev_email, password)}"}

    db = SessionLocal()
    try:
        seed_procurement_kb(db)
    finally:
        db.close()

    # GET /rules returns the 3 active procurement policies with 20 passages total
    rules_res = client.get("/rules", headers=headers)
    assert rules_res.status_code == 200
    assert len(rules_res.json()) == 3
    assert sum(len(r["passages"]) for r in rules_res.json()) == 20

    # Create a procurement proposal matching R-02, R-03 (via keyword), R-06, R-09
    prop_res = client.post(
        "/proposals",
        headers=headers,
        json={
            "title": "Server purchase",
            "raw_text": (
                "We will buy servers worth $60,000 from a single vendor with only one quote. "
                "The requester will also be the only approver. 50% of the payment will be made in advance."
            ),
        },
    )
    assert prop_res.status_code == 201
    prop_id = prop_res.json()["id"]

    # 1. No category filter -> finds 20 active chunks (never 0 / out_of_scope)
    ev_none = client.post(f"/proposals/{prop_id}/evaluate", headers=headers)
    assert ev_none.status_code == 201
    data_none = ev_none.json()
    assert data_none["result"] != "out_of_scope"
    retrieval_step = next(s for s in data_none["reasoning_steps"] if s["step_type"] == "policy_retrieval")
    assert "Searched 20 active policy chunk(s)" in retrieval_step["content"]

    # 2. Case-insensitive category match on SQLite ("Procurement" -> "procurement")
    ev_case = client.post(
        f"/proposals/{prop_id}/evaluate",
        headers=headers,
        json={"top_k": 5, "category": "Procurement"},
    )
    assert ev_case.status_code == 201
    assert ev_case.json()["result"] != "out_of_scope"
    case_step = next(s for s in ev_case.json()["reasoning_steps"] if s["step_type"] == "policy_retrieval")
    assert "Searched 20 active policy chunk(s)" in case_step["content"]

    # 3. Swagger default placeholder "string" is normalized to None -> still retrieves 20 chunks
    ev_swagger = client.post(
        f"/proposals/{prop_id}/evaluate",
        headers=headers,
        json={"top_k": 5, "category": "string"},
    )
    assert ev_swagger.status_code == 201
    assert ev_swagger.json()["result"] != "out_of_scope"
    swagger_step = next(s for s in ev_swagger.json()["reasoning_steps"] if s["step_type"] == "policy_retrieval")
    assert "Searched 20 active policy chunk(s)" in swagger_step["content"]

    # 4. Real unknown category still returns out_of_scope with an accurate reason
    ev_unknown = client.post(
        f"/proposals/{prop_id}/evaluate",
        headers=headers,
        json={"top_k": 5, "category": "nonexistent_cat"},
    )
    assert ev_unknown.status_code == 201
    assert ev_unknown.json()["result"] == "out_of_scope"
    insuff_step = next(s for s in ev_unknown.json()["reasoning_steps"] if s["step_type"] == "insufficient_evidence")
    assert "nonexistent_cat" in insuff_step["content"]

    # 5. Keyword indexing matches R-03 ("single vendor") even though rule text says "sole-source"
    matches_res = client.get(
        f"/proposals/{prop_id}/matches?top_k=10&category=procurement",
        headers=headers,
    )
    assert matches_res.status_code == 200
    refs = [m["section_ref"] for m in matches_res.json()["matches"]]
    assert "Corporate Policy 1.3 (R-03)" in refs
