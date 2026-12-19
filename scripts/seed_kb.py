"""Idempotent knowledge-base seeder for PolicyPilot (procurement domain).

Usage:
    python scripts/seed_kb.py
    python scripts/seed_kb.py --domain procurement
    python scripts/seed_kb.py --make-admin user@example.com

Never drops tables, never deletes rows, and never touches or prints .env.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running directly as `python scripts/seed_kb.py` from repo root.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy.orm import Session  # noqa: E402

from app.models import Policy, PolicyChunk, User  # noqa: E402

PROCUREMENT_POLICIES: list[dict] = [
    {
        "code": "CORPORATE-POLICY",
        "name": "Corporate Policy",
        "category": "procurement",
        "version": "1.0",
        "tags": ["procurement", "corporate", "governance"],
    },
    {
        "code": "FIN-REG-2024",
        "name": "Financial Regulations (2024)",
        "category": "procurement",
        "version": "1.0",
        "tags": ["procurement", "finance", "regulations"],
    },
    {
        "code": "INDUSTRY-GUIDELINES",
        "name": "Industry Guidelines",
        "category": "procurement",
        "version": "1.0",
        "tags": ["procurement", "privacy", "security", "compliance"],
    },
]

# Rule texts are stored verbatim — do not edit or paraphrase.
PROCUREMENT_RULES: list[dict] = [
    {
        "id": "R-01",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "1.1",
        "severity": "medium",
        "title": "Three Written Vendor Quotes",
        "text": "Any purchase above $10,000 requires at least three written vendor quotes.",
        "keywords": ["purchase", "10,000", "three", "written", "vendor", "quotes"],
        "compliant_template": "Before awarding this purchase above $10,000, at least three written vendor quotes will be collected and documented.",
    },
    {
        "id": "R-02",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "1.2",
        "severity": "high",
        "title": "Formal Competitive Tender",
        "text": "Any purchase above $50,000 must follow a formal competitive tender.",
        "keywords": ["purchase", "50,000", "formal", "competitive", "tender"],
        "compliant_template": "Because this purchase exceeds $50,000, supplier selection will be conducted through a formal competitive tender process.",
    },
    {
        "id": "R-03",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "1.3",
        "severity": "high",
        "title": "Sole-Source Justification Approval",
        "text": "A sole-source purchase requires a written justification approved by the Procurement Head.",
        "keywords": ["sole-source", "single vendor", "written", "justification", "procurement head"],
        "compliant_template": "This sole-source purchase is supported by a written justification formally approved by the Procurement Head prior to award.",
    },
    {
        "id": "R-04",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "2.1",
        "severity": "high",
        "title": "Finance Manager Dual Approval",
        "text": "Any purchase above $5,000 requires approval from the Finance Manager in addition to the department manager.",
        "keywords": ["purchase", "5,000", "approval", "finance manager", "department manager"],
        "compliant_template": "This purchase above $5,000 will obtain written approval from both the department manager and the Finance Manager before execution.",
    },
    {
        "id": "R-05",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "2.2",
        "severity": "high",
        "title": "CFO Approval Above $100k",
        "text": "Any purchase above $100,000 requires approval from the CFO.",
        "keywords": ["purchase", "100,000", "approval", "cfo"],
        "compliant_template": "Because this purchase exceeds $100,000, final written approval from the CFO will be secured before commitment.",
    },
    {
        "id": "R-06",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "2.3",
        "severity": "high",
        "title": "Segregation of Requester and Approver",
        "text": "The person who requests a purchase must not be its only approver.",
        "keywords": ["requester", "approver", "only approver", "self-approval", "segregation"],
        "compliant_template": "Approval for this purchase will be completed by an independent authorized approver other than the requester.",
    },
    {
        "id": "R-07",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "3.1",
        "severity": "high",
        "title": "Approved Vendor Master List",
        "text": "A vendor must be approved in the vendor master list before a contract is signed.",
        "keywords": ["vendor", "approved", "vendor master list", "contract", "signed"],
        "compliant_template": "The vendor will complete onboarding and receive approval in the vendor master list prior to contract signature.",
    },
    {
        "id": "R-08",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "3.2",
        "severity": "high",
        "title": "Conflict of Interest Disclosure",
        "text": "A vendor must disclose any conflict of interest with company employees before an award is made.",
        "keywords": ["vendor", "disclose", "conflict of interest", "employees", "award"],
        "compliant_template": "Prior to award, the vendor shall submit a signed declaration disclosing any conflict of interest with company employees.",
    },
    {
        "id": "R-09",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "3.3",
        "severity": "medium",
        "title": "Advance Payment Cap (30%)",
        "text": "A contract must not require more than 30% of its value to be paid in advance.",
        "keywords": ["contract", "30%", "advance", "prepayment", "upfront"],
        "compliant_template": "Advance payments under this contract shall not exceed 30% of the total contract value, with remaining amounts paid on milestone delivery.",
    },
    {
        "id": "R-10",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "4.1",
        "severity": "medium",
        "title": "Termination for Convenience Clause",
        "text": "A contract longer than 12 months must include a termination-for-convenience clause with no more than 30 days' notice.",
        "keywords": ["12 months", "termination-for-convenience", "termination", "30 days", "notice"],
        "compliant_template": "Either party may terminate this agreement for convenience upon no more than 30 days' prior written notice.",
    },
    {
        "id": "R-11",
        "policy_code": "CORPORATE-POLICY",
        "policy_name": "Corporate Policy",
        "section": "4.2",
        "severity": "high",
        "title": "No Order Splitting",
        "text": "A purchase must not be split into several smaller orders to stay under an approval threshold.",
        "keywords": ["split", "smaller orders", "approval threshold", "bypass", "purchase"],
        "compliant_template": "All related requirements will be consolidated into a single purchase order and routed under the applicable approval threshold.",
    },
    {
        "id": "R-12",
        "policy_code": "FIN-REG-2024",
        "policy_name": "Financial Regulations (2024)",
        "section": "2.1",
        "severity": "high",
        "title": "Approved Budget Line Reference",
        "text": "Every purchase must reference an approved budget line with enough remaining funds.",
        "keywords": ["purchase", "approved", "budget line", "remaining funds", "budget"],
        "compliant_template": "This purchase references an approved budget line verified to have sufficient remaining funds to cover the full commitment.",
    },
    {
        "id": "R-13",
        "policy_code": "FIN-REG-2024",
        "policy_name": "Financial Regulations (2024)",
        "section": "4.2",
        "severity": "medium",
        "title": "Three-Way Invoice Matching",
        "text": "An invoice must match the purchase order and the goods-received record before payment.",
        "keywords": ["invoice", "purchase order", "goods-received", "match", "payment"],
        "compliant_template": "Payment will be released only after the invoice is matched against both the purchase order and the goods-received record.",
    },
    {
        "id": "R-14",
        "policy_code": "FIN-REG-2024",
        "policy_name": "Financial Regulations (2024)",
        "section": "4.5",
        "severity": "high",
        "title": "Registered Vendor Bank Account Only",
        "text": "Payments must go only to the bank account registered for the vendor in the vendor master list.",
        "keywords": ["payments", "bank account", "registered", "vendor master list"],
        "compliant_template": "All payments shall be remitted exclusively to the vendor's verified bank account registered in the vendor master list.",
    },
    {
        "id": "R-15",
        "policy_code": "FIN-REG-2024",
        "policy_name": "Financial Regulations (2024)",
        "section": "5.1",
        "severity": "low",
        "title": "Foreign Currency Exchange Rate",
        "text": "A purchase in a foreign currency must state the exchange-rate source and date.",
        "keywords": ["foreign currency", "exchange-rate", "exchange rate", "source", "date"],
        "compliant_template": "This foreign-currency purchase specifies the authoritative exchange-rate source and effective conversion date.",
    },
    {
        "id": "R-16",
        "policy_code": "INDUSTRY-GUIDELINES",
        "policy_name": "Industry Guidelines",
        "section": "3.1",
        "severity": "high",
        "title": "Personal Data Processing Clause",
        "text": "A contract involving personal data must include a data-processing clause covering storage, access and deletion.",
        "keywords": ["personal data", "data-processing", "storage", "access", "deletion"],
        "compliant_template": "The agreement includes a data-processing addendum governing the secure storage, authorized access, and timely deletion of personal data.",
    },
    {
        "id": "R-17",
        "policy_code": "INDUSTRY-GUIDELINES",
        "policy_name": "Industry Guidelines",
        "section": "3.2",
        "severity": "high",
        "title": "Non-Disclosure Agreement Required",
        "text": "A vendor must sign a non-disclosure agreement before receiving confidential information.",
        "keywords": ["vendor", "non-disclosure agreement", "nda", "confidential information"],
        "compliant_template": "A mutually executed non-disclosure agreement shall be in place before any confidential information is shared with the vendor.",
    },
    {
        "id": "R-18",
        "policy_code": "INDUSTRY-GUIDELINES",
        "policy_name": "Industry Guidelines",
        "section": "3.4",
        "severity": "medium",
        "title": "IT Security & 72-Hour Breach Notice",
        "text": "A contract for IT or software services must set security requirements and a breach-notification period of no more than 72 hours.",
        "keywords": ["software", "security requirements", "breach-notification", "72 hours", "breach"],
        "compliant_template": "The vendor shall maintain defined security controls and notify the company of any security breach within 72 hours of discovery.",
    },
    {
        "id": "R-19",
        "policy_code": "INDUSTRY-GUIDELINES",
        "policy_name": "Industry Guidelines",
        "section": "5.2",
        "severity": "medium",
        "title": "High-Risk Vendor Insurance Proof",
        "text": "A vendor in a high-risk category must provide proof of valid insurance before the contract starts.",
        "keywords": ["high-risk", "vendor", "proof", "insurance", "contract"],
        "compliant_template": "Prior to contract commencement, the vendor shall provide a valid certificate of insurance covering the applicable risk category.",
    },
    {
        "id": "R-20",
        "policy_code": "INDUSTRY-GUIDELINES",
        "policy_name": "Industry Guidelines",
        "section": "6.1",
        "severity": "medium",
        "title": "Gift & Hospitality Disclosure ($100)",
        "text": "A gift or hospitality from a bidder worth more than $100 must be reported to Compliance.",
        "keywords": ["gift", "hospitality", "bidder", "100", "compliance"],
        "compliant_template": "Any gift or hospitality offered by a bidder with a value exceeding $100 will be promptly reported to Compliance.",
    },
]


def seed_procurement_kb(db: Session) -> dict[str, int]:
    """Idempotently seed the 3 procurement policies and 20 rule chunks."""
    policies_created = 0
    policies_skipped = 0
    chunks_created = 0
    chunks_skipped = 0

    policy_by_code: dict[str, Policy] = {}

    for pol_def in PROCUREMENT_POLICIES:
        existing = db.query(Policy).filter(Policy.code == pol_def["code"]).first()
        if existing is not None:
            policy_by_code[pol_def["code"]] = existing
            policies_skipped += 1
            continue

        policy = Policy(
            code=pol_def["code"],
            name=pol_def["name"],
            category=pol_def["category"],
            version=pol_def["version"],
            tags=list(pol_def["tags"]),
            is_active=True,
        )
        db.add(policy)
        db.flush()
        policy_by_code[pol_def["code"]] = policy
        policies_created += 1

    # Track per-policy chunk_index so newly added chunks continue sequentially.
    next_index_by_policy: dict[str, int] = {}
    for code, policy in policy_by_code.items():
        existing_chunks = (
            db.query(PolicyChunk)
            .filter(PolicyChunk.policy_id == policy.id)
            .all()
        )
        next_index_by_policy[code] = (
            max((c.chunk_index for c in existing_chunks), default=-1) + 1
        )

    for rule in PROCUREMENT_RULES:
        code = rule["policy_code"]
        policy = policy_by_code[code]
        section_ref = f"{rule['policy_name']} {rule['section']} ({rule['id']})"

        existing_chunk = (
            db.query(PolicyChunk)
            .filter(
                PolicyChunk.policy_id == policy.id,
                PolicyChunk.section_ref == section_ref,
            )
            .first()
        )
        if existing_chunk is not None:
            chunks_skipped += 1
            continue

        idx = next_index_by_policy[code]
        next_index_by_policy[code] = idx + 1

        chunk = PolicyChunk(
            policy_id=policy.id,
            section_ref=section_ref,
            title=rule["title"],
            content=rule["text"],
            keywords=[kw.lower() for kw in rule["keywords"]],
            compliant_template=rule["compliant_template"],
            rationale=f"Required by {rule['policy_name']} {rule['section']}.",
            severity=rule["severity"],
            chunk_index=idx,
        )
        db.add(chunk)
        chunks_created += 1

    db.commit()
    return {
        "policies_created": policies_created,
        "policies_skipped": policies_skipped,
        "chunks_created": chunks_created,
        "chunks_skipped": chunks_skipped,
    }


def make_admin(db: Session, email: str) -> User:
    """Promote an existing user to role='admin'. Raises LookupError if missing."""
    normalized = email.strip()
    if not normalized:
        raise ValueError("Email cannot be empty.")

    user = db.query(User).filter(User.email == normalized).first()
    if user is None:
        raise LookupError(f"User not found for email: {normalized}")

    if user.role != "admin":
        user.role = "admin"
        db.commit()
        db.refresh(user)
    return user


def main(argv: list[str] | None = None, session_factory=None) -> int:
    parser = argparse.ArgumentParser(
        description="Seed the PolicyPilot knowledge base idempotently."
    )
    parser.add_argument(
        "--domain",
        default="procurement",
        choices=["procurement"],
        help="Knowledge-base domain to seed (default: procurement).",
    )
    parser.add_argument(
        "--make-admin",
        dest="make_admin_email",
        metavar="EMAIL",
        default=None,
        help="Promote an existing user account to role 'admin'.",
    )
    args = parser.parse_args(argv)

    if session_factory is None:
        from app import models as _models  # noqa: F401
        from app.database import Base, SessionLocal, engine
        from app.migrations import ensure_schema_columns

        Base.metadata.create_all(bind=engine)
        ensure_schema_columns(engine)
        session_factory = SessionLocal

    db = session_factory()
    try:
        if args.domain == "procurement":
            stats = seed_procurement_kb(db)
            print(
                f"Seeded procurement KB: "
                f"{stats['policies_created']} policies created "
                f"({stats['policies_skipped']} skipped), "
                f"{stats['chunks_created']} chunks created "
                f"({stats['chunks_skipped']} skipped)."
            )

        if args.make_admin_email is not None:
            try:
                user = make_admin(db, args.make_admin_email)
            except (LookupError, ValueError) as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            print(f"Promoted user '{user.email}' to role 'admin'.")
    finally:
        db.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
