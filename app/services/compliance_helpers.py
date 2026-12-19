import hashlib
import re
from datetime import datetime, timezone

from app.schemas import AgentMessageResponse, ProposalClauseResponse, ViolationResponse


def split_proposal_into_clauses(raw_text: str | None) -> list[dict[str, str]]:
    """Split proposal text into stable clause objects (id, section, text)."""
    if not raw_text or not raw_text.strip():
        return []

    blocks = [b.strip() for b in re.split(r"\n\s*\n+", raw_text.strip()) if b.strip()]
    if len(blocks) == 1:
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        if len(lines) > 1:
            blocks = lines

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


def match_violation_to_clause(
    clauses: list[dict[str, str]],
    description: str,
    original_text: str | None = None,
) -> dict[str, str] | None:
    """Best-effort mapping of a violation back to a specific proposal clause."""
    if not clauses:
        return None

    target = (original_text or "").strip().lower()
    if target:
        for clause in clauses:
            c_lower = clause["text"].lower()
            if target in c_lower or c_lower in target:
                return clause

    desc_lower = (description or "").lower()
    best_clause: dict[str, str] | None = None
    best_overlap = 0
    desc_words = set(re.findall(r"[a-z0-9]{4,}", desc_lower))

    for clause in clauses:
        c_words = set(re.findall(r"[a-z0-9]{4,}", clause["text"].lower()))
        overlap = len(desc_words.intersection(c_words))
        if overlap > best_overlap:
            best_overlap = overlap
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
    viol_by_clause: dict[str, ViolationResponse] = {}
    for v in violations:
        if v.clause_id and v.clause_id not in viol_by_clause:
            viol_by_clause[v.clause_id] = v

    result: list[ProposalClauseResponse] = []
    for c in base_clauses:
        v = viol_by_clause.get(c["id"])
        if v:
            result.append(
                ProposalClauseResponse(
                    id=c["id"],
                    section=v.section or c["section"],
                    text=c["text"],
                    originalText=v.original_text or c["text"],
                    fixedText=v.suggested_fix or v.recommendation,
                    status=v.ui_severity,
                    violationId=v.id,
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
                )
            )
    return result


def build_final_document_text(
    clauses: list[ProposalClauseResponse],
    violations: list[ViolationResponse],
) -> str:
    viol_map = {v.id: v for v in violations}
    parts: list[str] = []
    for c in clauses:
        v = viol_map.get(c.violationId) if c.violationId else None
        if v and v.status == "accepted" and (c.fixedText or v.suggested_fix):
            parts.append(f"{c.section}\n{c.fixedText or v.suggested_fix}")
        elif v and v.status == "edited" and v.edited_text:
            parts.append(f"{c.section}\n{v.edited_text}")
        else:
            parts.append(f"{c.section}\n{c.text}")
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
