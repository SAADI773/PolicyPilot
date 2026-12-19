import hashlib
import re
from datetime import datetime, timezone

from app.schemas import AgentMessageResponse, ProposalClauseResponse, ViolationResponse


def format_policy_ref(policy_name: str | None, section_ref: str | None) -> str:
    """Format a policy citation without duplicating policy_name when section_ref already includes it."""
    name = (policy_name or "").strip()
    ref = (section_ref or "").strip()
    if ref and name:
        if name.lower() in ref.lower():
            return ref
        return f"{name} ({ref})"
    return ref or name or "Active Policies"


def split_proposal_into_clauses(raw_text: str | None) -> list[dict[str, str]]:
    """Split proposal text into stable clause objects (id, section, text)."""
    if not raw_text or not raw_text.strip():
        return []

    blocks = [b.strip() for b in re.split(r"\n\s*\n+", raw_text.strip()) if b.strip()]
    if len(blocks) == 1:
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        if len(lines) > 1:
            blocks = lines
        else:
            sentences = [
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", blocks[0])
                if s.strip()
            ]
            if len(sentences) > 1:
                blocks = sentences

    clauses: list[dict[str, str]] = []
    for idx, text in enumerate(blocks, start=1):
        clauses.append(
            {
                "id": f"cl-{idx}",
                "section": f"Clause {idx}",
                "text": text,
            }
        )
    return clauses


_CLAUSE_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "will", "must", "shall",
    "have", "has", "been", "being", "also", "more", "than", "into", "over", "under",
    "before", "after", "only", "made", "least", "such", "does", "fails", "fail",
    "policy", "corporate", "rule", "violation", "violates", "violating", "required",
    "requires", "requiring", "purchase", "proposal", "contract", "which", "instead",
}


def _clause_match_tokens(text: str) -> set[str]:
    raw = re.findall(r"\$?\d+(?:,\d+)*%?|[a-z]{3,}", (text or "").lower())
    return {tok.lstrip("$").replace(",", "") for tok in raw if tok not in _CLAUSE_STOPWORDS}


def match_violation_to_clause(
    clauses: list[dict[str, str]],
    description: str,
    original_text: str | None = None,
    recommendation: str | None = None,
) -> dict[str, str] | None:
    """Best-effort mapping of a violation back to its specific proposal clause."""
    if not clauses:
        return None

    target = (original_text or "").strip().lower()
    if target:
        for clause in clauses:
            c_lower = clause["text"].lower()
            if target in c_lower or c_lower in target:
                return clause

    best_clause: dict[str, str] | None = None
    best_score = 0.0
    desc_tokens = _clause_match_tokens(description)
    rec_tokens = _clause_match_tokens(recommendation or "")

    for clause in clauses:
        c_tokens = _clause_match_tokens(clause["text"])
        desc_overlap = len(desc_tokens.intersection(c_tokens))
        rec_overlap = len(rec_tokens.intersection(c_tokens))
        score = desc_overlap * 2.0 + rec_overlap * 0.5
        if score > best_score:
            best_score = score
            best_clause = clause

    return best_clause or clauses[0]


def map_severity_to_ui(severity: str | None) -> str:
    """Map backend severity enum (low/medium/high/critical) to frontend badge."""
    if (severity or "").strip().lower() in {"high", "critical"}:
        return "violation"
    return "warning"


def compute_score_impacts(severities: list[str]) -> list[int]:
    """Assign realistic score_impact weights that sum to a bounded penalty."""
    if not severities:
        return []
    weights = {"critical": 16, "high": 12, "medium": 8, "low": 5}
    raw = [weights.get(s.lower(), 10) for s in severities]
    total = sum(raw)
    if total <= 52:
        return raw
    scale = 52 / total
    return [max(4, round(w * scale)) for w in raw]


def compute_compliance_score(violations: list) -> int:
    """Calculate 0-100 score aligned with the frontend's formula."""
    if not violations:
        return 100
    impacts = [
        int(v.score_impact) if v.score_impact is not None else 10
        for v in violations
    ]
    total_impact = sum(impacts)
    base = max(40, 97 - total_impact)
    gained = sum(
        int(v.score_impact) if v.score_impact is not None else 10
        for v in violations
        if getattr(v, "review_status", "open") in {"accepted", "edited"}
    )
    return min(97, max(15, base + gained))


NON_SCORED_RESULTS = {"needs_review", "out_of_scope"}

_URL_RE = re.compile(r"https?://[^\s'\"<>)]+", re.IGNORECASE)
_QUERY_SECRET_RE = re.compile(
    r"([?&](?:key|api_key|apikey|token|access_token|secret)=)[^\s&'\"<>)]+",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_HEADER_KEY_RE = re.compile(
    r"((?:x-goog-api-key|x-api-key|api[_-]?key)\s*[:=]\s*)['\"]?[^\s,;'\"<>)]+",
    re.IGNORECASE,
)
_KEY_TOKEN_RE = re.compile(
    r"\b(?:AIza[0-9A-Za-z_\-]{8,}|sk-[0-9A-Za-z_\-]{8,}|gsk_[0-9A-Za-z_\-]{8,})\b"
)


def sanitize_error(exc: BaseException | str, max_len: int = 500) -> str:
    """Strip URLs, query strings, and API-key-like tokens from error messages."""
    text = str(exc or "").strip()
    if not text:
        return "Unexpected error"
    text = _URL_RE.sub("[redacted-url]", text)
    text = _QUERY_SECRET_RE.sub(r"\1[redacted]", text)
    text = _BEARER_RE.sub(r"\1[redacted]", text)
    text = _HEADER_KEY_RE.sub(r"\1[redacted]", text)
    text = _KEY_TOKEN_RE.sub("[redacted-key]", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len]


def resolve_evaluation_score(
    evaluation,
    raw_violations: list | None = None,
) -> int | None:
    """Return numeric score only for definitive compliant/non_compliant evaluations."""
    if getattr(evaluation, "status", None) == "failed":
        return None
    result = getattr(evaluation, "result", None)
    if result in NON_SCORED_RESULTS or result is None:
        return None
    stored = getattr(evaluation, "compliance_score", None)
    if stored is not None:
        return int(stored)
    if raw_violations is not None:
        return compute_compliance_score(raw_violations)
    return 100 if result == "compliant" else None


def audit_status_label(status: str | None, result: str | None) -> str:
    """Map evaluation status/result to audit-log display label (never from score)."""
    if status == "failed":
        return "Failed"
    if result == "compliant":
        return "Approved"
    if result == "non_compliant":
        return "Non-Compliant"
    if result == "out_of_scope":
        return "Out of Scope"
    return "Needs Review"


def build_verification_hash(
    evaluation_id: str,
    proposal_id: str,
    score: int | None,
) -> str:
    score_part = "none" if score is None else str(score)
    digest = hashlib.sha256(f"{evaluation_id}:{proposal_id}:{score_part}".encode("utf-8")).hexdigest()
    return f"0x{digest[:24]}"


def build_clauses_with_violations(
    raw_text: str | None,
    violations: list[ViolationResponse],
) -> list[ProposalClauseResponse]:
    base_clauses = split_proposal_into_clauses(raw_text)
    viols_by_clause: dict[str, list[ViolationResponse]] = {}
    for v in violations:
        clause_key = v.clause_id
        if not clause_key and base_clauses:
            matched = match_violation_to_clause(
                base_clauses, v.description, v.original_text, v.recommendation
            )
            clause_key = matched["id"] if matched else None
        if clause_key:
            viols_by_clause.setdefault(clause_key, []).append(v)

    result: list[ProposalClauseResponse] = []
    for c in base_clauses:
        clause_viols = viols_by_clause.get(c["id"], [])
        if clause_viols:
            # Prefer highest severity violation as primary while preserving all IDs and fixes.
            primary = next(
                (v for v in clause_viols if v.ui_severity == "violation"),
                clause_viols[0],
            )
            fixes: list[str] = []
            for v in clause_viols:
                fix = (v.suggested_fix or v.recommendation or "").strip()
                if fix and fix not in fixes:
                    fixes.append(fix)
            combined_fix = "\n".join(fixes) if fixes else None
            result.append(
                ProposalClauseResponse(
                    id=c["id"],
                    section=primary.section or c["section"],
                    text=c["text"],
                    originalText=primary.original_text or c["text"],
                    fixedText=combined_fix,
                    status=primary.ui_severity,
                    violationId=primary.id,
                    violationIds=[v.id for v in clause_viols],
                    suggestedFixes=fixes,
                )
            )
        else:
            result.append(
                ProposalClauseResponse(
                    id=c["id"],
                    section=c["section"],
                    text=c["text"],
                    status="compliant",
                    violationId=None,
                    violationIds=[],
                    suggestedFixes=[],
                )
            )
    return result


def compute_review_complete(evaluation, violations: list) -> bool:
    """Return True when all violations on a completed evaluation have a human decision."""
    if getattr(evaluation, "status", None) != "completed":
        return False
    if not violations:
        return getattr(evaluation, "result", None) == "compliant"
    return all(
        getattr(v, "review_status", "open") in {"accepted", "edited", "rejected"}
        for v in violations
    )


def _apply_fixes_to_clause(
    clause: ProposalClauseResponse,
    clause_viols: list[ViolationResponse],
) -> str:
    """Apply every accepted/edited violation fix associated with a clause."""
    applied: list[str] = []
    for v in clause_viols:
        if v.status == "accepted":
            fix = (v.suggested_fix or v.recommendation or "").strip()
            if fix and fix not in applied:
                applied.append(fix)
        elif v.status == "edited":
            fix = (v.edited_text or v.suggested_fix or v.recommendation or "").strip()
            if fix and fix not in applied:
                applied.append(fix)
    if applied:
        return " ".join(applied)
    return clause.text


def build_revised_proposal_text(
    clauses: list[ProposalClauseResponse],
    violations: list[ViolationResponse],
) -> str:
    """Build clean revised proposal text by applying accepted/edited fixes (no section headings)."""
    viol_map = {v.id: v for v in violations}
    parts: list[str] = []
    for c in clauses:
        ids = c.violationIds or ([c.violationId] if c.violationId else [])
        clause_viols = [viol_map[vid] for vid in ids if vid in viol_map]
        parts.append(_apply_fixes_to_clause(c, clause_viols))
    return "\n\n".join(part for part in parts if part.strip())


def build_final_document_text(
    clauses: list[ProposalClauseResponse],
    violations: list[ViolationResponse],
) -> str:
    viol_map = {v.id: v for v in violations}
    parts: list[str] = []
    for c in clauses:
        ids = c.violationIds or ([c.violationId] if c.violationId else [])
        clause_viols = [viol_map[vid] for vid in ids if vid in viol_map]
        parts.append(f"{c.section}\n{_apply_fixes_to_clause(c, clause_viols)}")
    return "\n\n".join(parts)


def build_default_agent_messages(
    proposal_title: str,
    clause_count: int,
    violation_count: int,
    active_rule_count: int,
    first_violation_id: str | None = None,
) -> list[dict]:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    return [
        {
            "id": f"msg-worker-{proposal_title[:12]}-{ts.replace(':', '')}",
            "agent": "worker",
            "name": "Worker Agent",
            "role": "Proposal Drafter",
            "timestamp": ts,
            "content": f'Prepared "{proposal_title}" ({clause_count} clauses) and sent it to the Audit Agent for checking.',
            "citation": None,
            "violationId": None,
            "whySummary": "Split document into individual clauses without altering your original wording.",
        },
        {
            "id": f"msg-policy-{proposal_title[:12]}-{ts.replace(':', '')}",
            "agent": "policy",
            "name": "Audit Agent",
            "role": "Rule Checker",
            "timestamp": ts,
            "content": (
                f"Checked against {active_rule_count} active policy chunk(s). Found {violation_count} "
                f"{'issue' if violation_count == 1 else 'issues'} with reasons and suggested rewrites for your approval."
                if violation_count > 0
                else f"Checked against {active_rule_count} active policy chunk(s). No direct violations were flagged."
            ),
            "citation": (
                f"{violation_count} Suggested Fixes" if violation_count > 0 else "All Clear"
            ),
            "violationId": first_violation_id,
            "whySummary": "Evaluated each clause against active policies in the knowledge base.",
        },
    ]


def ensure_agent_messages(raw_messages: list | None) -> list[AgentMessageResponse]:
    if not raw_messages:
        return []
    out: list[AgentMessageResponse] = []
    for item in raw_messages:
        try:
            out.append(AgentMessageResponse.model_validate(item))
        except Exception:
            continue
    return out


def format_relative_time(dt: datetime | None) -> str:
    if dt is None:
        return "Recently"
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    diff = int((now - dt).total_seconds())
    if diff < 60:
        return "Just now"
    if diff < 3600:
        mins = max(1, diff // 60)
        return f"{mins}m ago"
    if diff < 86400:
        hrs = max(1, diff // 3600)
        return f"{hrs}h ago"
    return dt.strftime("%Y-%m-%d")
