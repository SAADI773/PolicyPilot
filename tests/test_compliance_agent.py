from uuid import uuid4

from app.agents.compliance_agent import FALLBACK_MODEL_NAME, run_compliance_evaluation
from app.config import settings
from app.models import Proposal, User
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


def test_compliance_agent_outcomes_and_failure_scenarios(client, SessionLocal, monkeypatch):
    admin_email = f"cmp_adm_{uuid4().hex[:10]}@example.com"
    reviewer_email = f"cmp_rev_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    # Force deterministic fallback mode (no external API key)
    monkeypatch.setattr(settings, "llm_provider", "fallback")
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "llm_api_key", "")

    _create_user(SessionLocal, admin_email, password, role="admin")
    reviewer = _create_user(SessionLocal, reviewer_email, password, role="reviewer")
    admin_headers = {"Authorization": f"Bearer {_login(client, admin_email, password)}"}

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

        res_compliant = run_compliance_evaluation(
            db=db, proposal=p_compliant, category="security"
        )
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

        res_non = run_compliance_evaluation(
            db=db, proposal=p_non_compliant, category="security"
        )
        assert res_non.evaluation.status == "completed"
        assert res_non.evaluation.result == "non_compliant"
        assert len(res_non.violations) >= 1
        for viol in res_non.violations:
            assert viol.policy_chunk_id in chunk_ids
            assert viol.severity in {"low", "medium", "high", "critical"}
            assert viol.description
            assert viol.recommendation

        # 3. Out-of-scope scenario (insufficient policy evidence)
        p_insufficient = Proposal(
            user_id=reviewer.id,
            title="Office Cafeteria Catering Menu",
            raw_text="Weekly vegetarian lunch options and coffee bean supplier selection.",
        )
        db.add(p_insufficient)
        db.flush()

        res_insuff = run_compliance_evaluation(
            db=db, proposal=p_insufficient, category="security"
        )
        assert res_insuff.evaluation.status == "completed"
        assert res_insuff.evaluation.result == "out_of_scope"
        assert res_insuff.evaluation.compliance_score is None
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

        res_ambig = run_compliance_evaluation(
            db=db, proposal=p_ambiguous, category="security"
        )
        assert res_ambig.evaluation.status == "completed"
        assert res_ambig.evaluation.result == "needs_review"
        assert res_ambig.evaluation.compliance_score is None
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

        res_fail = run_compliance_evaluation(db=db, proposal=p_empty)
        assert res_fail.evaluation.status == "failed"
        assert res_fail.evaluation.result is None
        assert res_fail.evaluation.compliance_score is None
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

        monkeypatch.setattr(settings, "llm_provider", "openai")
        monkeypatch.setattr(settings, "openai_api_key", "test-placeholder-key")
        monkeypatch.setattr(settings, "llm_model", "gpt-4o-mini")
        monkeypatch.setattr("app.agents.compliance_agent.httpx.post", lambda *a, **kw: _FakeResponse())

        res_llm = run_compliance_evaluation(
            db=db, proposal=p_non_compliant, category="security", allow_llm_fallback=False
        )
        assert res_llm.evaluation.status == "completed", res_llm.evaluation.error_message
        assert res_llm.evaluation.model_name == "gpt-4o-mini"
        assert res_llm.evaluation.result == "non_compliant"
        assert len(res_llm.violations) == 1
        assert res_llm.violations[0].policy_chunk_id == first_chunk_id
        assert res_llm.violations[0].severity == "critical"
    finally:
        db.close()
