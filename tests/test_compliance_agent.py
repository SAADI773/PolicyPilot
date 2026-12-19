from uuid import uuid4

from fastapi.testclient import TestClient

from app.agents.compliance_agent import FALLBACK_MODEL_NAME, run_compliance_evaluation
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


def test_compliance_agent_outcomes_and_failure_scenarios(monkeypatch):
    admin_email = f"cmp_adm_{uuid4().hex[:10]}@example.com"
    reviewer_email = f"cmp_rev_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    created_policy_ids: list[str] = []
    created_proposal_ids: list[str] = []
    created_evaluation_ids: list[str] = []

    orig_provider = settings.llm_provider
    orig_openai_key = settings.openai_api_key
    orig_gemini_key = settings.gemini_api_key
    orig_llm_key = settings.llm_api_key

    try:
        # Force deterministic fallback mode (no external API key)
        settings.llm_provider = "fallback"
        settings.openai_api_key = ""
        settings.gemini_api_key = ""
        settings.llm_api_key = ""

        _create_user(admin_email, password, role="admin")
        reviewer = _create_user(reviewer_email, password, role="reviewer")
        admin_headers = {"Authorization": f"Bearer {_login(admin_email, password)}"}

        # Create active security policy with two distinct chunks
        pol_res = client.post(
            "/policies",
            headers=admin_headers,
            json={
                "name": "Enterprise Security Policy",
                "category": "security",
                "version": "1.0",
                "chunk_size": 150,
                "content": (
                    "# Section 1: Data Encryption\n"
                    "All customer PII must be encrypted at rest using AES-256 and in transit using TLS 1.3.\n\n"
                    "# Section 2: Production Access\n"
                    "Production database access requires MFA and quarterly access audit logging."
                ),
            },
        )
        assert pol_res.status_code == 201
        policy_data = pol_res.json()
        policy_id = policy_data["id"]
        created_policy_ids.append(policy_id)
        chunk_ids = {c["id"] for c in policy_data["chunks"]}
        first_chunk_id = policy_data["chunks"][0]["id"]

        db = SessionLocal()
        try:
            # 1. Compliant scenario
            p_compliant = Proposal(
                user_id=reviewer.id,
                title="Secure Customer Vault",
                raw_text=(
                    "Customer PII is encrypted at rest using AES-256 and transmitted over TLS 1.3. "
                    "Production database access enforces MFA and quarterly audit logging."
                ),
            )
            db.add(p_compliant)
            db.flush()
            created_proposal_ids.append(p_compliant.id)

            res_compliant = run_compliance_evaluation(
                db=db, proposal=p_compliant, category="security"
            )
            created_evaluation_ids.append(res_compliant.evaluation.id)
            assert res_compliant.evaluation.status == "completed"
            assert res_compliant.evaluation.result == "compliant"
            assert res_compliant.evaluation.model_name == FALLBACK_MODEL_NAME
            assert (res_compliant.evaluation.duration_ms or 0) >= 1
            assert res_compliant.evaluation.completed_at is not None
            assert len(res_compliant.violations) == 0
            assert len(res_compliant.reasoning_steps) >= 3
            assert [s.step_order for s in res_compliant.reasoning_steps] == list(
                range(1, len(res_compliant.reasoning_steps) + 1)
            )

            # 2. Non-compliant scenario
            p_non_compliant = Proposal(
                user_id=reviewer.id,
                title="Fast Legacy Export",
                raw_text=(
                    "Customer PII will be stored in plaintext without encryption for faster queries. "
                    "Engineers will log in to the production database without MFA."
                ),
            )
            db.add(p_non_compliant)
            db.flush()
            created_proposal_ids.append(p_non_compliant.id)

            res_non = run_compliance_evaluation(
                db=db, proposal=p_non_compliant, category="security"
            )
            created_evaluation_ids.append(res_non.evaluation.id)
            assert res_non.evaluation.status == "completed"
            assert res_non.evaluation.result == "non_compliant"
            assert len(res_non.violations) >= 1
            for viol in res_non.violations:
                assert viol.policy_chunk_id in chunk_ids
                assert viol.severity in {"low", "medium", "high", "critical"}
                assert viol.description
                assert viol.recommendation

            # 3. Needs-review scenario (insufficient policy evidence)
            p_insufficient = Proposal(
                user_id=reviewer.id,
                title="Office Cafeteria Catering Menu",
                raw_text="Weekly vegetarian lunch options and coffee bean supplier selection.",
            )
            db.add(p_insufficient)
            db.flush()
            created_proposal_ids.append(p_insufficient.id)

            res_insuff = run_compliance_evaluation(
                db=db, proposal=p_insufficient, category="security"
            )
            created_evaluation_ids.append(res_insuff.evaluation.id)
            assert res_insuff.evaluation.status == "completed"
            assert res_insuff.evaluation.result == "needs_review"
            assert len(res_insuff.violations) == 0
            assert any(
                s.step_type == "insufficient_evidence"
                for s in res_insuff.reasoning_steps
            )

            # 4. Needs-review scenario (ambiguous / undecided proposal)
            p_ambiguous = Proposal(
                user_id=reviewer.id,
                title="Customer PII Draft",
                raw_text=(
                    "Customer PII storage encryption with AES-256 and TLS 1.3 is TBD "
                    "and pending review by infrastructure."
                ),
            )
            db.add(p_ambiguous)
            db.flush()
            created_proposal_ids.append(p_ambiguous.id)

            res_ambig = run_compliance_evaluation(
                db=db, proposal=p_ambiguous, category="security"
            )
            created_evaluation_ids.append(res_ambig.evaluation.id)
            assert res_ambig.evaluation.status == "completed"
            assert res_ambig.evaluation.result == "needs_review"
            assert any(
                s.step_type == "ambiguity_check" for s in res_ambig.reasoning_steps
            )

            # 5. Failure scenario (empty proposal text)
            p_empty = Proposal(
                user_id=reviewer.id,
                title="Empty Proposal",
                raw_text="   ",
            )
            db.add(p_empty)
            db.flush()
            created_proposal_ids.append(p_empty.id)

            res_fail = run_compliance_evaluation(db=db, proposal=p_empty)
            created_evaluation_ids.append(res_fail.evaluation.id)
            assert res_fail.evaluation.status == "failed"
            assert res_fail.evaluation.result is None
            assert res_fail.evaluation.error_message is not None
            assert "no readable text" in res_fail.evaluation.error_message.lower()
            assert any(s.step_type == "error" for s in res_fail.reasoning_steps)

            # 6. LLM API path test (mocked OpenAI HTTP response)
            class _FakeResponse:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {
                        "choices": [
                            {
                                "message": {
                                    "content": (
                                        '{"result": "non_compliant", '
                                        '"summary": "Plaintext PII violates encryption policy.", '
                                        '"violations": ['
                                        f'{{"policy_chunk_id": "{first_chunk_id}", '
                                        '"severity": "critical", '
                                        '"description": "PII stored without encryption.", '
                                        '"recommendation": "Enable AES-256 encryption."}, '
                                        '{"policy_chunk_id": "nonexistent-chunk-id", '
                                        '"severity": "low", '
                                        '"description": "Hallucinated chunk id should be dropped.", '
                                        '"recommendation": "Ignored"}'
                                        '], '
                                        '"reasoning": ["Checked PII encryption clause against proposal."]}'
                                    )
                                }
                            }
                        ]
                    }

            settings.llm_provider = "openai"
            settings.openai_api_key = "test-placeholder-key"
            settings.llm_model = "gpt-4o-mini"
            monkeypatch.setattr("app.agents.compliance_agent.httpx.post", lambda *a, **kw: _FakeResponse())

            res_llm = run_compliance_evaluation(
                db=db, proposal=p_non_compliant, category="security", allow_llm_fallback=False
            )
            created_evaluation_ids.append(res_llm.evaluation.id)
            assert res_llm.evaluation.status == "completed", res_llm.evaluation.error_message
            assert res_llm.evaluation.model_name == "gpt-4o-mini"
            assert res_llm.evaluation.result == "non_compliant"
            assert len(res_llm.violations) == 1
            assert res_llm.violations[0].policy_chunk_id == first_chunk_id
            assert res_llm.violations[0].severity == "critical"
        finally:
            db.close()
    finally:
        settings.llm_provider = orig_provider
        settings.openai_api_key = orig_openai_key
        settings.gemini_api_key = orig_gemini_key
        settings.llm_api_key = orig_llm_key
        _cleanup(
            policy_ids=created_policy_ids,
            proposal_ids=created_proposal_ids,
            evaluation_ids=created_evaluation_ids,
            user_emails=[admin_email, reviewer_email],
        )
