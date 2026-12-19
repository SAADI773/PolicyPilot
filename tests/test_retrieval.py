from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Policy, PolicyChunk, Proposal, User
from app.security import hash_password
from app.services.retrieval import retrieve_relevant_chunks

client = TestClient(app)


def _create_user(email: str, password: str, role: str) -> User:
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


def _login(email: str, password: str) -> str:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def _cleanup(
    policy_ids: list[str],
    proposal_ids: list[str],
    user_emails: list[str],
) -> None:
    db = SessionLocal()
    try:
        if proposal_ids:
            db.query(Proposal).filter(Proposal.id.in_(proposal_ids)).delete(
                synchronize_session=False
            )
        if policy_ids:
            db.query(PolicyChunk).filter(PolicyChunk.policy_id.in_(policy_ids)).delete(
                synchronize_session=False
            )
            db.query(Policy).filter(Policy.id.in_(policy_ids)).delete(
                synchronize_session=False
            )
        if user_emails:
            db.query(User).filter(User.email.in_(user_emails)).delete(
                synchronize_session=False
            )
        db.commit()
    finally:
        db.close()


def test_policy_retrieval_ranking_active_filtering_and_limits():
    admin_email = f"ret_adm_{uuid4().hex[:10]}@example.com"
    rev_a_email = f"ret_reva_{uuid4().hex[:10]}@example.com"
    rev_b_email = f"ret_revb_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    created_policy_ids: list[str] = []
    created_proposal_ids: list[str] = []

    try:
        _create_user(admin_email, password, role="admin")
        _create_user(rev_a_email, password, role="reviewer")
        _create_user(rev_b_email, password, role="reviewer")

        admin_headers = {"Authorization": f"Bearer {_login(admin_email, password)}"}
        rev_a_headers = {"Authorization": f"Bearer {_login(rev_a_email, password)}"}
        rev_b_headers = {"Authorization": f"Bearer {_login(rev_b_email, password)}"}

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
        created_policy_ids.append(sec_policy_id)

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
        created_policy_ids.append(hr_policy_id)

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
        created_policy_ids.append(inactive_policy_id)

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
        created_proposal_ids.append(proposal_id)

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
    finally:
        _cleanup(
            created_policy_ids,
            created_proposal_ids,
            [admin_email, rev_a_email, rev_b_email],
        )
