from uuid import uuid4

from fastapi.testclient import TestClient

from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.models import (
    Evaluation,
    Policy,
    PolicyChunk,
    Proposal,
    ReasoningStep,
    User,
    Violation,
)
from app.security import hash_password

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
    evaluation_ids: list[str],
    user_emails: list[str],
) -> None:
    db = SessionLocal()
    try:
        if evaluation_ids:
            db.query(ReasoningStep).filter(
                ReasoningStep.evaluation_id.in_(evaluation_ids)
            ).delete(synchronize_session=False)
            db.query(Violation).filter(
                Violation.evaluation_id.in_(evaluation_ids)
            ).delete(synchronize_session=False)
            db.query(Evaluation).filter(Evaluation.id.in_(evaluation_ids)).delete(
                synchronize_session=False
            )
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


def test_end_to_end_evaluation_workflow_outcomes_and_permissions():
    admin_email = f"e2e_adm_{uuid4().hex[:10]}@example.com"
    rev_a_email = f"e2e_reva_{uuid4().hex[:10]}@example.com"
    rev_b_email = f"e2e_revb_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    created_policy_ids: list[str] = []
    created_proposal_ids: list[str] = []
    created_evaluation_ids: list[str] = []

    orig_provider = settings.llm_provider
    try:
        settings.llm_provider = "fallback"

        # 1. Register reviewer A via public /auth/register and create admin + reviewer B
        reg_res = client.post(
            "/auth/register",
            json={"email": rev_a_email, "password": password},
        )
        assert reg_res.status_code == 201
        _create_user(admin_email, password, role="admin")
        _create_user(rev_b_email, password, role="reviewer")

        # 2. Login as all three users
        admin_headers = {"Authorization": f"Bearer {_login(admin_email, password)}"}
        rev_a_headers = {"Authorization": f"Bearer {_login(rev_a_email, password)}"}
        rev_b_headers = {"Authorization": f"Bearer {_login(rev_b_email, password)}"}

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
        created_policy_ids.append(pol_res.json()["id"])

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
        created_proposal_ids.append(p_comp_id)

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
        created_proposal_ids.append(p_non_id)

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
        created_proposal_ids.append(p_review_id)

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
        created_evaluation_ids.append(ev_comp_data["id"])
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
        created_evaluation_ids.append(ev_non_data["id"])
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
        created_evaluation_ids.append(ev_rev_data["id"])
        assert ev_rev_data["status"] == "completed"
        assert ev_rev_data["result"] == "needs_review"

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
    finally:
        settings.llm_provider = orig_provider
        _cleanup(
            policy_ids=created_policy_ids,
            proposal_ids=created_proposal_ids,
            evaluation_ids=created_evaluation_ids,
            user_emails=[admin_email, rev_a_email, rev_b_email],
        )
