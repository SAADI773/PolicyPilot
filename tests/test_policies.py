from uuid import uuid4

from app.models import Evaluation, Policy, PolicyChunk, Proposal, User, Violation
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


def test_policy_crud_chunking_permissions_and_history_preservation(client, SessionLocal):
    admin_email = f"pol_admin_{uuid4().hex[:10]}@example.com"
    reviewer_email = f"pol_rev_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    admin_user = _create_user(SessionLocal, admin_email, password, role="admin")
    _create_user(SessionLocal, reviewer_email, password, role="reviewer")

    admin_token = _login(client, admin_email, password)
    reviewer_token = _login(client, reviewer_email, password)

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}

    # 1. Unauthenticated requests return 401
    assert client.get("/policies").status_code == 401
    assert client.post("/policies", json={"name": "Test", "content": "Rule 1"}).status_code == 401

    # 2. Reviewer cannot create policy (403)
    rev_create = client.post(
        "/policies",
        headers=reviewer_headers,
        json={"name": "Data Policy", "content": "Encrypt all PII."},
    )
    assert rev_create.status_code == 403

    # 3. Validation rejects blank name or blank content (422)
    bad_create = client.post(
        "/policies",
        headers=admin_headers,
        json={"name": "   ", "content": "Valid text"},
    )
    assert bad_create.status_code == 422

    bad_content = client.post(
        "/policies",
        headers=admin_headers,
        json={"name": "Valid Name", "content": "   "},
    )
    assert bad_content.status_code == 422

    # 4. Admin creates policy with multiple sections -> automatically chunked
    policy_text = (
        "# Section 1: Data Protection\n"
        "All customer personal data must be encrypted at rest using AES-256.\n\n"
        "# Section 2: Access Control\n"
        "Production databases require multi-factor authentication and least-privilege roles."
    )
    create_res = client.post(
        "/policies",
        headers=admin_headers,
        json={
            "name": "Security Baseline",
            "category": "security",
            "version": "1.0",
            "content": policy_text,
            "chunk_size": 120,
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    policy_id = created["id"]

    assert created["name"] == "Security Baseline"
    assert created["is_active"] is True
    assert created["chunk_count"] >= 2
    assert [c["chunk_index"] for c in created["chunks"]] == list(
        range(len(created["chunks"]))
    )
    assert created["chunks"][0]["section_ref"] == "Section 1: Data Protection"

    # 5. Reviewer can list and view active policies
    rev_list = client.get("/policies", headers=reviewer_headers)
    assert rev_list.status_code == 200
    assert any(p["id"] == policy_id for p in rev_list.json())

    rev_get = client.get(f"/policies/{policy_id}", headers=reviewer_headers)
    assert rev_get.status_code == 200
    assert rev_get.json()["chunk_count"] == created["chunk_count"]

    # 6. Reviewer cannot update or deactivate policies (403)
    assert (
        client.patch(
            f"/policies/{policy_id}",
            headers=reviewer_headers,
            json={"name": "Hijacked"},
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/policies/{policy_id}", headers=reviewer_headers).status_code
        == 403
    )

    # 7. Admin updates policy content before any evaluation references it -> updates in-place
    update_res = client.patch(
        f"/policies/{policy_id}",
        headers=admin_headers,
        json={
            "name": "Security Baseline Updated",
            "content": "# Section 1: Encryption\nEncrypt all PII at rest and in transit.",
        },
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["id"] == policy_id
    assert updated["name"] == "Security Baseline Updated"
    assert updated["archived_previous_policy_id"] is None
    referenced_chunk_id = updated["chunks"][0]["id"]

    # 8. Simulate an existing violation referencing that chunk -> updating content must preserve history
    db = SessionLocal()
    try:
        proposal = Proposal(
            user_id=admin_user.id,
            title="Test Proposal",
            raw_text="Sample proposal text",
        )
        db.add(proposal)
        db.flush()

        evaluation = Evaluation(
            proposal_id=proposal.id,
            status="completed",
            result="non_compliant",
            summary="Test summary",
        )
        db.add(evaluation)
        db.flush()

        violation = Violation(
            evaluation_id=evaluation.id,
            policy_chunk_id=referenced_chunk_id,
            severity="high",
            description="Missing encryption details",
            recommendation="Specify AES-256 encryption.",
        )
        db.add(violation)
        db.commit()
    finally:
        db.close()

    versioned_res = client.patch(
        f"/policies/{policy_id}",
        headers=admin_headers,
        json={"content": "# Section 1: Updated Encryption\nUse AES-256 and TLS 1.3."},
    )
    assert versioned_res.status_code == 200
    versioned = versioned_res.json()
    new_policy_id = versioned["id"]

    assert new_policy_id != policy_id
    assert versioned["archived_previous_policy_id"] == policy_id
    assert versioned["version"] == "1.1"
    assert versioned["is_active"] is True

    # Verify old referenced chunk still exists and old policy is inactive
    db = SessionLocal()
    try:
        old_policy = db.query(Policy).filter(Policy.id == policy_id).first()
        old_chunk = (
            db.query(PolicyChunk)
            .filter(PolicyChunk.id == referenced_chunk_id)
            .first()
        )
        assert old_policy is not None
        assert old_policy.is_active is False
        assert old_chunk is not None
    finally:
        db.close()

    # 9. Admin soft-deactivates the new policy -> chunks preserved, hidden from reviewers
    del_res = client.delete(f"/policies/{new_policy_id}", headers=admin_headers)
    assert del_res.status_code == 200
    assert del_res.json()["is_active"] is False

    rev_list_after = client.get(
        "/policies?include_inactive=true", headers=reviewer_headers
    )
    assert rev_list_after.status_code == 200
    assert all(
        p["id"] not in {policy_id, new_policy_id} for p in rev_list_after.json()
    )
    assert (
        client.get(f"/policies/{new_policy_id}", headers=reviewer_headers).status_code
        == 404
    )

    # Admin can still inspect inactive policy
    adm_get_inactive = client.get(
        f"/policies/{new_policy_id}", headers=admin_headers
    )
    assert adm_get_inactive.status_code == 200
    assert adm_get_inactive.json()["is_active"] is False
