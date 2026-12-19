"""Tests for scripts/seed_kb.py on the isolated SQLite fixture."""

from app.models import Policy, PolicyChunk, User
from app.security import hash_password
from scripts.seed_kb import PROCUREMENT_RULES, main, seed_procurement_kb

EXPECTED_RULES = [
    ("R-01", "Corporate Policy", "1.1", "medium", "Any purchase above $10,000 requires at least three written vendor quotes."),
    ("R-02", "Corporate Policy", "1.2", "high", "Any purchase above $50,000 must follow a formal competitive tender."),
    ("R-03", "Corporate Policy", "1.3", "high", "A sole-source purchase requires a written justification approved by the Procurement Head."),
    ("R-04", "Corporate Policy", "2.1", "high", "Any purchase above $5,000 requires approval from the Finance Manager in addition to the department manager."),
    ("R-05", "Corporate Policy", "2.2", "high", "Any purchase above $100,000 requires approval from the CFO."),
    ("R-06", "Corporate Policy", "2.3", "high", "The person who requests a purchase must not be its only approver."),
    ("R-07", "Corporate Policy", "3.1", "high", "A vendor must be approved in the vendor master list before a contract is signed."),
    ("R-08", "Corporate Policy", "3.2", "high", "A vendor must disclose any conflict of interest with company employees before an award is made."),
    ("R-09", "Corporate Policy", "3.3", "medium", "A contract must not require more than 30% of its value to be paid in advance."),
    ("R-10", "Corporate Policy", "4.1", "medium", "A contract longer than 12 months must include a termination-for-convenience clause with no more than 30 days' notice."),
    ("R-11", "Corporate Policy", "4.2", "high", "A purchase must not be split into several smaller orders to stay under an approval threshold."),
    ("R-12", "Financial Regulations (2024)", "2.1", "high", "Every purchase must reference an approved budget line with enough remaining funds."),
    ("R-13", "Financial Regulations (2024)", "4.2", "medium", "An invoice must match the purchase order and the goods-received record before payment."),
    ("R-14", "Financial Regulations (2024)", "4.5", "high", "Payments must go only to the bank account registered for the vendor in the vendor master list."),
    ("R-15", "Financial Regulations (2024)", "5.1", "low", "A purchase in a foreign currency must state the exchange-rate source and date."),
    ("R-16", "Industry Guidelines", "3.1", "high", "A contract involving personal data must include a data-processing clause covering storage, access and deletion."),
    ("R-17", "Industry Guidelines", "3.2", "high", "A vendor must sign a non-disclosure agreement before receiving confidential information."),
    ("R-18", "Industry Guidelines", "3.4", "medium", "A contract for IT or software services must set security requirements and a breach-notification period of no more than 72 hours."),
    ("R-19", "Industry Guidelines", "5.2", "medium", "A vendor in a high-risk category must provide proof of valid insurance before the contract starts."),
    ("R-20", "Industry Guidelines", "6.1", "medium", "A gift or hospitality from a bidder worth more than $100 must be reported to Compliance."),
]


def test_seed_kb_is_idempotent_and_exact(SessionLocal):
    # First seed
    db = SessionLocal()
    try:
        first = seed_procurement_kb(db)
        assert first == {
            "policies_created": 3,
            "policies_skipped": 0,
            "chunks_created": 20,
            "chunks_skipped": 0,
        }

        # Second seed must create no duplicates
        second = seed_procurement_kb(db)
        assert second == {
            "policies_created": 0,
            "policies_skipped": 3,
            "chunks_created": 0,
            "chunks_skipped": 20,
        }

        policies = db.query(Policy).all()
        assert len(policies) == 3
        assert {p.code: p.name for p in policies} == {
            "CORPORATE-POLICY": "Corporate Policy",
            "FIN-REG-2024": "Financial Regulations (2024)",
            "INDUSTRY-GUIDELINES": "Industry Guidelines",
        }
        assert all(p.category == "procurement" and p.version == "1.0" and p.is_active for p in policies)

        chunks = db.query(PolicyChunk).all()
        assert len(chunks) == 20
        assert len(PROCUREMENT_RULES) == 20

        chunk_by_ref = {c.section_ref: c for c in chunks}
        for rule_id, policy_name, section, severity, text in EXPECTED_RULES:
            expected_ref = f"{policy_name} {section} ({rule_id})"
            assert expected_ref in chunk_by_ref, f"Missing chunk {expected_ref}"
            chunk = chunk_by_ref[expected_ref]
            assert chunk.content == text
            assert chunk.severity == severity
            assert chunk.title
            assert chunk.compliant_template
            assert chunk.rationale == f"Required by {policy_name} {section}."
            assert isinstance(chunk.keywords, list) and 4 <= len(chunk.keywords) <= 6
            assert all(kw == kw.lower() for kw in chunk.keywords)
    finally:
        db.close()


def test_seed_kb_make_admin_promotes_and_errors_on_unknown(SessionLocal, capsys):
    db = SessionLocal()
    try:
        user = User(
            email="reviewer@example.com",
            password_hash=hash_password("StrongPassword123!"),
            role="reviewer",
        )
        db.add(user)
        db.commit()
    finally:
        db.close()

    # Promote existing reviewer -> admin via CLI main()
    code_ok = main(["--domain", "procurement", "--make-admin", "reviewer@example.com"], session_factory=SessionLocal)
    assert code_ok == 0

    db = SessionLocal()
    try:
        updated = db.query(User).filter(User.email == "reviewer@example.com").first()
        assert updated is not None and updated.role == "admin"
    finally:
        db.close()

    # Unknown email -> non-zero exit with clear error message
    code_err = main(["--make-admin", "nobody@example.com"], session_factory=SessionLocal)
    captured = capsys.readouterr()
    assert code_err != 0
    assert "not found" in captured.err.lower()
    assert "nobody@example.com" in captured.err
