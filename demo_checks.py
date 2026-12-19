"""Offline rule-based checker (Demo mode, no API key needed).

Each rule has simple keyword/regex logic. For every rule we look at the
LAST mention in the draft, so an "AMENDMENTS" section added by Auto-fix
overrides the original wording. This is a demo engine, not real NLP:
use Groq mode for real documents.
"""
import re
from types import SimpleNamespace

NA = "Not Applicable"
NEVER = r"(?!)"  # regex that never matches


# ---------- helpers ----------
def _money(t):
    vals = []
    for m in re.finditer(r"\$\s?([\d,]+(?:\.\d+)?)\s*(k|m|million)?", t):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = m.group(2) or ""
        if unit == "k":
            v *= 1e3
        elif unit in ("m", "million"):
            v *= 1e6
        vals.append(v)
    return vals


def _months(t):
    vals = [int(x) for x in re.findall(r"(\d+)\s*-?\s*months?", t)]
    vals += [int(x) * 12 for x in re.findall(r"(\d+)\s*-?\s*years?", t)]
    return max(vals, default=0)


def _ctx(draft):
    t = draft.lower()
    return SimpleNamespace(t=t, amount=max(_money(t), default=0), months=_months(t))


def _last_match(t, pat):
    last = None
    for m in re.finditer(pat, t):
        last = m
    return last


def _state(t, pos, neg):
    p = _last_match(t, pos)
    n = _last_match(t, neg)
    if not p and not n:
        return None
    if p and not n:
        return "pos"
    if n and not p:
        return "neg"
    return "pos" if p.end() > n.end() else "neg"


def _line_at(text, pos):
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    end = len(text) if end == -1 else end
    return text[start:end].strip()


# ---------- special checks ----------
def _r09(c, draft):
    ms = list(re.finditer(
        r"(\d+(?:\.\d+)?)\s*%[^.\n]*advance|advance[^.\n]*?(\d+(?:\.\d+)?)\s*%", c.t))
    if not ms:
        return "Needs Review", "(not found in draft)", "Advance payment share could not be determined."
    m = ms[-1]
    pct = float(m.group(1) or m.group(2))
    passage = _line_at(draft, m.start())
    if pct > 30:
        return "Violation", passage, f"Advance payment is {pct:g}%, above the 30% limit."
    return "Pass", passage, f"Advance payment is {pct:g}%, within the 30% limit."


_R10_POS = r"termination[- ]for[- ]convenience"
_R10_NEG = r"no termination"


def _r10(c, draft):
    s = _state(c.t, _R10_POS, _R10_NEG)
    if s == "neg":
        m = _last_match(c.t, _R10_NEG)
        return "Violation", _line_at(draft, m.start()), \
            f"Contract is {c.months} months but has no termination-for-convenience clause."
    if s is None:
        return "Violation", "(not found in draft)", \
            f"Contract is {c.months} months; no termination-for-convenience clause found."
    m = _last_match(c.t, _R10_POS)
    line = _line_at(draft, m.start())
    d = re.search(r"(\d+)\s*days", line.lower())
    if not d:
        return "Needs Review", line, "Clause found, but the notice period is not stated."
    if int(d.group(1)) > 30:
        return "Violation", line, f"Notice period is {d.group(1)} days, above the 30-day limit."
    return "Pass", line, f"Termination-for-convenience clause with {d.group(1)} days' notice."


def _r18(c, draft):
    ms = list(re.finditer(r"breach[^.\n]*?(\d+)\s*hours?", c.t))
    sec = "security requirement" in c.t
    if not ms:
        return "Violation", "(not found in draft)", \
            "No breach-notification period stated for an IT/software contract."
    m = ms[-1]
    hours = int(m.group(1))
    passage = _line_at(draft, m.start())
    if hours > 72:
        return "Violation", passage, f"Breach notification is {hours} hours, above the 72-hour limit."
    if not sec:
        return "Violation", passage, "Breach period is fine, but security requirements are not set."
    return "Pass", passage, f"Security requirements set; breach notification within {hours} hours."


# ---------- rule logic table ----------
_purchase = lambda c: c.amount > 0 or "vendor" in c.t  # noqa: E731

LOGIC = {
    "R-01": dict(
        applies=lambda c: c.amount > 10000,
        pos=r"\b(three|3|four|4|five|5)\s+(written\s+)?(vendor\s+)?quotes",
        neg=r"\b(one|1|two|2|single)\s+(written\s+)?(vendor\s+)?quotes?\b",
        default="Violation",
        fix="Three written vendor quotes were obtained and attached."),
    "R-02": dict(
        applies=lambda c: c.amount > 50000,
        pos=r"tender (was )?(completed|conducted|held)",
        neg=r"direct award|no (formal )?(competitive )?tender|without (a )?tender",
        default="Violation",
        fix="Procurement method changed: formal competitive tender completed."),
    "R-03": dict(
        applies=lambda c: bool(re.search(r"sole[- ]source|single[- ]source|direct award", c.t)),
        pos=r"sole[- ]source justification|justification approved by (the )?procurement head",
        neg=NEVER, default="Violation",
        fix="Sole-source justification approved by the Procurement Head is attached."),
    "R-04": dict(
        applies=lambda c: c.amount > 5000,
        pos=r"finance manager", neg=r"no finance manager", default="Violation",
        fix="Finance Manager approval obtained in addition to the department manager."),
    "R-05": dict(
        applies=lambda c: c.amount > 100000,
        pos=r"\bcfo\b|chief financial officer", neg=r"no cfo", default="Violation",
        fix="CFO approval obtained."),
    "R-06": dict(
        applies=lambda c: bool(re.search(r"requested by|requester", c.t)),
        pos=r"second approver|independent",
        neg=r"requester only|only approver|self[- ]approv", default="Violation",
        fix="Independent second approver added: Department Manager signs off."),
    "R-07": dict(
        applies=_purchase,
        pos=r"(approved|registered|listed) in the vendor master list",
        neg=r"not (yet )?(in|on) the vendor master list|not an approved vendor",
        default="Needs Review",
        fix="Vendor is approved and registered in the vendor master list."),
    "R-08": dict(
        applies=_purchase,
        pos=r"conflict[- ]of[- ]interest disclosure|no conflicts? of interest",
        neg=r"undisclosed conflict|conflict of interest[^.\n]*not disclosed|related to[^.\n]*employee",
        default="Needs Review",
        fix="Vendor conflict-of-interest disclosure received: no conflicts with company employees."),
    "R-09": dict(
        applies=lambda c: "advance" in c.t, special=_r09,
        fix="Advance payment reduced to 30% of contract value."),
    "R-10": dict(
        applies=lambda c: c.months > 12, special=_r10,
        fix="Termination-for-convenience clause added with 30 days' notice."),
    "R-11": dict(
        applies=lambda c: bool(re.search(r"split|smaller orders", c.t)),
        pos=r"single order|not split", neg=r"split into|several smaller|multiple smaller",
        default="Violation",
        fix="This is a single order and is not split to stay under approval thresholds."),
    "R-12": dict(
        applies=_purchase,
        pos=r"budget line", neg=r"no budget|budget (is )?not specified", default="Needs Review",
        fix="Funds are available on approved budget line BL-100."),
    "R-13": dict(
        applies=lambda c: "invoice" in c.t,
        pos=r"match(es)? the purchase order|matched (to|with) the purchase order",
        neg=r"without (matching|goods[- ]received)|no goods[- ]received",
        default="Needs Review",
        fix="Invoice must match the purchase order and goods-received record before payment."),
    "R-14": dict(
        applies=lambda c: bool(re.search(r"payment|bank account", c.t)),
        pos=r"bank account registered|registered (bank )?account|account registered",
        neg=r"different bank|new bank account|personal (bank )?account|third[- ]party account",
        default="Needs Review",
        fix="Payments go only to the bank account registered for the vendor in the vendor master list."),
    "R-15": dict(
        applies=lambda c: bool(re.search(
            r"\b(eur|gbp|inr|jpy|cad|aud)\b|€|£|₹|foreign currency|exchange rate", c.t)),
        pos=r"exchange[- ]rate source", neg=NEVER, default="Violation",
        fix="Exchange-rate source (ECB) and date (12 Dec 2026) are stated."),
    "R-16": dict(
        applies=lambda c: "personal data" in c.t,
        pos=r"data[- ]processing (clause|agreement)", neg=r"no data[- ]processing",
        default="Violation",
        fix="Data-processing clause added covering storage, access and deletion."),
    "R-17": dict(
        applies=_purchase,
        pos=r"non-disclosure agreement", neg=r"no nda|nda not", default="Needs Review",
        fix="Vendor signs a non-disclosure agreement before receiving confidential information."),
    "R-18": dict(
        applies=lambda c: bool(re.search(r"software|\bit services\b|saas|cloud", c.t)),
        special=_r18,
        fix="Security requirements are set and breach notification is within 72 hours."),
    "R-19": dict(
        applies=lambda c: bool(re.search(r"high[- ]risk", c.t)),
        pos=r"proof of (valid )?insurance", neg=NEVER, default="Violation",
        fix="Proof of valid insurance is provided before the contract starts."),
    "R-20": dict(
        applies=lambda c: bool(re.search(r"\bgift|hospitality", c.t)),
        pos=r"reported to compliance", neg=r"not reported|unreported", default="Violation",
        fix="Gift or hospitality from the bidder over $100 is reported to Compliance."),
}

FIX_CLAUSES = {rid: L["fix"] for rid, L in LOGIC.items()}


def evaluate_rule(rule, draft):
    """Return (outcome, passage, explanation) for one rule."""
    c = _ctx(draft)
    L = LOGIC[rule["id"]]
    if not L["applies"](c):
        return NA, "", "Rule does not apply to this draft."
    if "special" in L:
        return L["special"](c, draft)
    s = _state(c.t, L["pos"], L["neg"])
    if s == "pos":
        m = _last_match(c.t, L["pos"])
        return "Pass", _line_at(draft, m.start()), "Draft addresses this requirement."
    if s == "neg":
        m = _last_match(c.t, L["neg"])
        return "Violation", _line_at(draft, m.start()), "Draft conflicts with this requirement."
    if L["default"] == "Violation":
        return "Violation", "(not found in draft)", "Draft does not contain what this rule requires."
    return "Needs Review", "(not found in draft)", \
        "Draft is silent on this requirement; a human should confirm."


def rule_applies(rule_id, draft):
    """Deterministic trigger check (used to stop the AI from flagging rules that do not apply)."""
    return bool(LOGIC[rule_id]["applies"](_ctx(draft)))
