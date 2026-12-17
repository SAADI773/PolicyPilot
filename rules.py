"""Seed knowledge base: the 20 procurement sample rules from PRD Appendix A.

Rule text is stored word for word so citations can be string-matched (FR-7).
These are illustrative demo rules, not real regulations or legal advice.
"""

CP = "Corporate Policy"
FR = "Financial Regulations (2024)"
IG = "Industry Guidelines"

RULES = [
    {"id": "R-01", "source": CP, "section": "1.1", "severity": "Medium",
     "text": "Any purchase above $10,000 requires at least three written vendor quotes."},
    {"id": "R-02", "source": CP, "section": "1.2", "severity": "High",
     "text": "Any purchase above $50,000 must follow a formal competitive tender."},
    {"id": "R-03", "source": CP, "section": "1.3", "severity": "High",
     "text": "A sole-source purchase requires a written justification approved by the Procurement Head."},
    {"id": "R-04", "source": CP, "section": "2.1", "severity": "High",
     "text": "Any purchase above $5,000 requires approval from the Finance Manager in addition to the department manager."},
    {"id": "R-05", "source": CP, "section": "2.2", "severity": "High",
     "text": "Any purchase above $100,000 requires approval from the CFO."},
    {"id": "R-06", "source": CP, "section": "2.3", "severity": "High",
     "text": "The person who requests a purchase must not be its only approver."},
    {"id": "R-07", "source": CP, "section": "3.1", "severity": "High",
     "text": "A vendor must be approved in the vendor master list before a contract is signed."},
    {"id": "R-08", "source": CP, "section": "3.2", "severity": "High",
     "text": "A vendor must disclose any conflict of interest with company employees before an award is made."},
    {"id": "R-09", "source": CP, "section": "3.3", "severity": "Medium",
     "text": "A contract must not require more than 30% of its value to be paid in advance."},
    {"id": "R-10", "source": CP, "section": "4.1", "severity": "Medium",
     "text": "A contract longer than 12 months must include a termination-for-convenience clause with no more than 30 days' notice."},
    {"id": "R-11", "source": CP, "section": "4.2", "severity": "High",
     "text": "A purchase must not be split into several smaller orders to stay under an approval threshold."},
    {"id": "R-12", "source": FR, "section": "2.1", "severity": "High",
     "text": "Every purchase must reference an approved budget line with enough remaining funds."},
    {"id": "R-13", "source": FR, "section": "4.2", "severity": "Medium",
     "text": "An invoice must match the purchase order and the goods-received record before payment."},
    {"id": "R-14", "source": FR, "section": "4.5", "severity": "High",
     "text": "Payments must go only to the bank account registered for the vendor in the vendor master list."},
    {"id": "R-15", "source": FR, "section": "5.1", "severity": "Low",
     "text": "A purchase in a foreign currency must state the exchange-rate source and date."},
    {"id": "R-16", "source": IG, "section": "3.1", "severity": "High",
     "text": "A contract involving personal data must include a data-processing clause covering storage, access and deletion."},
    {"id": "R-17", "source": IG, "section": "3.2", "severity": "High",
     "text": "A vendor must sign a non-disclosure agreement before receiving confidential information."},
    {"id": "R-18", "source": IG, "section": "3.4", "severity": "Medium",
     "text": "A contract for IT or software services must set security requirements and a breach-notification period of no more than 72 hours."},
    {"id": "R-19", "source": IG, "section": "5.2", "severity": "Medium",
     "text": "A vendor in a high-risk category must provide proof of valid insurance before the contract starts."},
    {"id": "R-20", "source": IG, "section": "6.1", "severity": "Medium",
     "text": "A gift or hospitality from a bidder worth more than $100 must be reported to Compliance."},
]

RULES_BY_ID = {r["id"]: r for r in RULES}
