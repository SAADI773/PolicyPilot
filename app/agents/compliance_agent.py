from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import re
import time

import httpx
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.config import settings
from app.models import Evaluation, Proposal, ReasoningStep, Violation
from app.services.compliance_helpers import (
    build_default_agent_messages,
    build_verification_hash,
    compute_compliance_score,
    compute_score_impacts,
    format_policy_ref,
    map_severity_to_ui,
    match_violation_to_clause,
    sanitize_error,
    split_proposal_into_clauses,
)
from app.services.retrieval import RetrievedPolicyChunk, retrieve_relevant_chunks, tokenize

FALLBACK_MODEL_NAME = "policypilot-heuristic-v1"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
RETIRED_GEMINI_MODELS = {"gemini-2.5-flash": DEFAULT_GEMINI_MODEL}
VALID_RESULTS = {"compliant", "non_compliant", "needs_review", "out_of_scope"}
VALID_SEVERITIES = {"low", "medium", "high", "critical"}

MIN_EVIDENCE_SCORE = 0.08

NEGATION_WORDS = {
    "no", "not", "never", "without", "skip", "skipped", "disable", "disabled",
    "lack", "lacks", "lacking", "missing", "omit", "omitted", "bypass",
    "bypassed", "avoid", "exempt", "none",
}

UNSAFE_TERMS = {
    "plaintext", "plain-text", "unencrypted", "cleartext", "clear-text",
    "publicly", "unauthenticated", "shared-password", "hardcoded",
}

AMBIGUITY_MARKERS = (
    "tbd",
    "to be determined",
    "to be decided",
    "pending review",
    "not yet decided",
    "unclear",
    "placeholder",
    "later phase",
)

MANDATORY_MARKERS = ("must", "shall", "required", "mandatory", "requires")
PROHIBITION_MARKERS = ("must not", "prohibited", "forbidden", "never", "shall not", "do not")

CRITICAL_TERMS = {
    "pii", "personal", "encrypt", "encryption", "aes-256", "aes", "password",
    "credential", "secret", "plaintext", "unencrypted", "cleartext", "publicly",
}
HIGH_TERMS = {
    "mfa", "multi-factor", "authentication", "tls", "tls-1.3", "https", "audit",
    "consent", "authorization", "access", "backup", "retention",
}


@dataclass
class DetectedViolationData:
    policy_chunk_id: str
    severity: str
    description: str
    recommendation: str


@dataclass
class ComplianceRunOutput:
    evaluation: Evaluation
    violations: list[Violation]
    reasoning_steps: list[ReasoningStep]


def _resolve_gemini_model(configured_model: str | None) -> str:
    """Normalize configured Gemini model ID and map retired defaults to a supported model."""
    model = (configured_model or "").strip()
    if model.startswith("models/"):
        model = model[len("models/"):].strip()
    if not model:
        return DEFAULT_GEMINI_MODEL
    replacement = RETIRED_GEMINI_MODELS.get(model)
    if replacement:
        logger.warning(
            "Configured Gemini model '%s' is unavailable to new users (HTTP 404); using '%s'. "
            "Update LLM_MODEL in your environment.",
            model,
            replacement,
        )
        return replacement
    return model


def _resolve_llm_config() -> tuple[str, str, str]:
    """Return (provider, api_key, model_name) based on settings."""
    provider = (settings.llm_provider or "auto").strip().lower()
    if provider == "fallback":
        return ("fallback", "", FALLBACK_MODEL_NAME)

    if provider == "openai":
        key = settings.openai_api_key or settings.llm_api_key
        if key:
            return ("openai", key, settings.llm_model or "gpt-4o-mini")
        return ("fallback", "", FALLBACK_MODEL_NAME)

    if provider == "gemini":
        key = settings.gemini_api_key or settings.llm_api_key
        if key:
            return ("gemini", key, _resolve_gemini_model(settings.llm_model))
        return ("fallback", "", FALLBACK_MODEL_NAME)

    # Auto mode: check OpenAI first, then Gemini, else fallback
    if settings.openai_api_key:
        return ("openai", settings.openai_api_key, settings.llm_model or "gpt-4o-mini")
    if settings.gemini_api_key:
        return ("gemini", settings.gemini_api_key, _resolve_gemini_model(settings.llm_model))
    if settings.llm_api_key:
        return ("openai", settings.llm_api_key, settings.llm_model or "gpt-4o-mini")

    return ("fallback", "", FALLBACK_MODEL_NAME)


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def _determine_severity(terms: set[str], default: str = "medium") -> str:
    if terms.intersection(CRITICAL_TERMS):
        return "critical"
    if terms.intersection(HIGH_TERMS):
        return "high"
    return default


def _build_recommendation(chunk: RetrievedPolicyChunk, issue_terms: set[str]) -> str:
    policy_label = chunk.policy_name
    if chunk.section_ref:
        policy_label = f"{policy_label} ({chunk.section_ref})"

    if "mfa" in issue_terms or "multi-factor" in issue_terms or "authentication" in issue_terms:
        return (
            f"Enforce multi-factor authentication (MFA) and document authentication "
            f"controls to satisfy {policy_label}."
        )
    if issue_terms.intersection({"encrypt", "encryption", "aes", "aes-256", "plaintext", "unencrypted", "cleartext"}):
        return (
            f"Encrypt all sensitive data at rest (e.g., AES-256) and remove plaintext "
            f"storage to comply with {policy_label}."
        )
    if issue_terms.intersection({"tls", "https"}):
        return (
            f"Require encrypted transport (such as TLS 1.3 / HTTPS) for all data "
            f"transmissions per {policy_label}."
        )
    if "audit" in issue_terms:
        return f"Add regular access auditing and logging controls required by {policy_label}."
    if "consent" in issue_terms:
        return f"Document explicit user consent capture and tracking per {policy_label}."

    return (
        f"Update the proposal to explicitly satisfy the requirement in {policy_label}: "
        f"\"{chunk.content[:140]}\""
    )


def _evaluate_with_fallback(
    proposal: Proposal,
    matches: list[RetrievedPolicyChunk],
    total_active_chunks: int,
    category: str | None = None,
) -> tuple[str, str, list[DetectedViolationData], list[tuple[str, str]]]:
    """Deterministic compliance analyzer when no external LLM API key is used."""
    proposal_text = "\n".join(p for p in (proposal.title, proposal.raw_text or "") if p)
    proposal_lower = proposal_text.lower()
    proposal_sentences = _split_sentences(proposal_text)
    proposal_tokens = set(tokenize(proposal_text))

    steps: list[tuple[str, str]] = []
    violations: list[DetectedViolationData] = []

    # Check if we have sufficient policy evidence
    strong_matches = [m for m in matches if m.score >= MIN_EVIDENCE_SCORE]
    if total_active_chunks == 0 or not strong_matches:
        if total_active_chunks == 0 and category and category.strip():
            reason = f"No active policy chunks matched category '{category.strip()}'."
        elif total_active_chunks == 0:
            reason = "No active policy chunks exist in the database."
        else:
            reason = f"No active policy chunks met the minimum evidence score ({MIN_EVIDENCE_SCORE})."
        steps.append(
            (
                "insufficient_evidence",
                f"{reason} Cannot reliably confirm compliance without inventing policy rules.",
            )
        )
        summary = (
            "Out of scope (heuristic): insufficient matching policy evidence was found to verify "
            "compliance automatically. Please review manually or ensure relevant policies are active."
        )
        return ("out_of_scope", summary, [], steps)

    seen_chunk_ids: set[str] = set()

    for chunk in strong_matches:
        chunk_tokens = set(tokenize(chunk.content))
        shared_terms = chunk_tokens.intersection(proposal_tokens)
        chunk_lower = chunk.content.lower()
        policy_label = (
            f"{chunk.policy_name} - {chunk.section_ref}"
            if chunk.section_ref
            else chunk.policy_name
        )

        # 1. Check proposal sentences for negations/unsafe practices tied to this chunk
        chunk_violation_found = False
        for sentence in proposal_sentences:
            sent_lower = sentence.lower()
            sent_raw_words = set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", sent_lower))
            sent_tokens = set(tokenize(sentence))
            sent_shared = sent_tokens.intersection(chunk_tokens)

            has_negation = bool(sent_raw_words.intersection(NEGATION_WORDS))
            has_unsafe = bool(sent_raw_words.intersection(UNSAFE_TERMS))

            if (has_negation or has_unsafe) and (sent_shared or has_unsafe):
                relevant_terms = sent_shared or sent_raw_words.intersection(UNSAFE_TERMS)
                severity = _determine_severity(
                    relevant_terms | sent_raw_words.intersection(UNSAFE_TERMS),
                    default="high",
                )
                desc = (
                    f"Potential conflict with {policy_label}: proposal states "
                    f"\"{sentence}\" which contradicts policy requirement "
                    f"\"{chunk.content[:180]}\"."
                )
                rec = _build_recommendation(chunk, relevant_terms | sent_raw_words)
                if chunk.chunk_id not in seen_chunk_ids:
                    violations.append(
                        DetectedViolationData(
                            policy_chunk_id=chunk.chunk_id,
                            severity=severity,
                            description=desc,
                            recommendation=rec,
                        )
                    )
                    seen_chunk_ids.add(chunk.chunk_id)
                chunk_violation_found = True
                steps.append(
                    (
                        "clause_analysis",
                        f"[{policy_label}] (score={chunk.score}) Flagged {severity} violation from statement: \"{sentence}\".",
                    )
                )
                break

        if chunk_violation_found:
            continue

        # 2. Check prohibition clauses in policy ("must not", "prohibited", etc.)
        is_prohibition = any(marker in chunk_lower for marker in PROHIBITION_MARKERS)
        if is_prohibition and len(shared_terms) >= 2:
            # Check if proposal mentions those terms without negation
            for sentence in proposal_sentences:
                sent_lower = sentence.lower()
                sent_raw_words = set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", sent_lower))
                sent_shared = set(tokenize(sentence)).intersection(chunk_tokens)
                if len(sent_shared) >= 2 and not sent_raw_words.intersection(NEGATION_WORDS):
                    severity = _determine_severity(sent_shared, default="high")
                    desc = (
                        f"Potential prohibited practice under {policy_label}: "
                        f"proposal mentions \"{sentence}\" against prohibition "
                        f"\"{chunk.content[:180]}\"."
                    )
                    rec = _build_recommendation(chunk, sent_shared)
                    violations.append(
                        DetectedViolationData(
                            policy_chunk_id=chunk.chunk_id,
                            severity=severity,
                            description=desc,
                            recommendation=rec,
                        )
                    )
                    seen_chunk_ids.add(chunk.chunk_id)
                    chunk_violation_found = True
                    steps.append(
                        (
                            "clause_analysis",
                            f"[{policy_label}] (score={chunk.score}) Flagged {severity} violation against prohibited-practice clause.",
                        )
                    )
                    break

        if chunk_violation_found:
            continue

        # 3. Check mandatory controls missing when policy chunk is strongly relevant
        # Skip guessing missing controls on explicitly ambiguous/TBD drafts unless contradicted above
        has_ambiguity = any(marker in proposal_lower for marker in AMBIGUITY_MARKERS)
        is_mandatory = any(marker in chunk_lower for marker in MANDATORY_MARKERS)
        canonical_map = {"encryption": "encrypt", "authentication": "authenticate"}
        norm_chunk_controls = {
            canonical_map.get(t, t) for t in chunk_tokens.intersection(CRITICAL_TERMS | HIGH_TERMS)
        }
        norm_proposal_tokens = {canonical_map.get(t, t) for t in proposal_tokens}
        missing_controls = norm_chunk_controls - norm_proposal_tokens
        if (
            not has_ambiguity
            and is_mandatory
            and chunk.score >= 0.2
            and missing_controls
            and shared_terms
        ):
            severity = _determine_severity(missing_controls, default="medium")
            missing_list = ", ".join(sorted(missing_controls))
            desc = (
                f"Missing mandatory control(s) ({missing_list}) required by {policy_label}: "
                f"\"{chunk.content[:180]}\"."
            )
            rec = _build_recommendation(chunk, missing_controls)
            violations.append(
                DetectedViolationData(
                    policy_chunk_id=chunk.chunk_id,
                    severity=severity,
                    description=desc,
                    recommendation=rec,
                )
            )
            seen_chunk_ids.add(chunk.chunk_id)
            steps.append(
                (
                    "clause_analysis",
                    f"[{policy_label}] (score={chunk.score}) Flagged {severity} violation: missing required control(s) {missing_list}.",
                )
            )
            continue

        steps.append(
            (
                "clause_analysis",
                f"[{policy_label}] (score={chunk.score}) No direct violation detected; matched terms: {', '.join(chunk.matched_terms) or 'none'}.",
            )
        )

    has_ambiguity = any(marker in proposal_lower for marker in AMBIGUITY_MARKERS)

    if violations:
        summary = (
            f"Non-compliant (heuristic): detected {len(violations)} policy violation(s) across "
            f"{len(strong_matches)} matched active policy chunk(s)."
        )
        return ("non_compliant", summary, violations, steps)

    if has_ambiguity:
        steps.append(
            (
                "ambiguity_check",
                "Proposal contains unresolved/placeholder terms (e.g., TBD or pending review) requiring human verification.",
            )
        )
        summary = (
            "Needs review (heuristic): no explicit violations were detected, but the proposal contains "
            "incomplete or undecided details (such as TBD/pending items) that require manual review."
        )
        return ("needs_review", summary, [], steps)

    summary = (
        f"Compliant (heuristic): evaluated against {len(strong_matches)} relevant active policy chunk(s) "
        f"with no policy violations detected."
    )
    return ("compliant", summary, [], steps)


def _call_llm_evaluator(
    provider: str,
    api_key: str,
    model_name: str,
    proposal: Proposal,
    matches: list[RetrievedPolicyChunk],
) -> tuple[str, str, list[DetectedViolationData], list[tuple[str, str]]]:
    """Call OpenAI or Gemini REST API and parse strict JSON evaluation output."""
    chunks_payload = [
        {
            "chunk_id": m.chunk_id,
            "policy_name": m.policy_name,
            "section_ref": m.section_ref,
            "score": m.score,
            "content": m.content,
        }
        for m in matches
    ]

    system_prompt = (
        "You are PolicyPilot, an AI compliance reviewer. Evaluate the proposal ONLY against "
        "the provided policy chunks. Never invent policy rules or claim certainty without evidence. "
        "If no policy evidence covers the proposal, return result='out_of_scope'. "
        "If proposal details are ambiguous/incomplete, return result='needs_review'. "
        "Return strict JSON with keys: "
        "result ('compliant' | 'non_compliant' | 'needs_review' | 'out_of_scope'), "
        "summary (string), "
        "violations (list of {policy_chunk_id, severity ('low'|'medium'|'high'|'critical'), description, recommendation}), "
        "reasoning (list of short step strings)."
    )
    user_prompt = json.dumps(
        {
            "proposal_title": proposal.title,
            "proposal_text": proposal.raw_text,
            "retrieved_policy_chunks": chunks_payload,
        }
    )

    timeout = settings.llm_timeout_seconds
    if provider == "openai":
        response = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model_name,
                "response_format": {"type": "json_object"},
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=timeout,
        )
        response.raise_for_status()
        raw_content = response.json()["choices"][0]["message"]["content"]
    elif provider == "gemini":
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent"
        )
        response = httpx.post(
            url,
            headers={"x-goog-api-key": api_key},
            json={
                "contents": [
                    {"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}
                ],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": 0.1,
                },
            },
            timeout=timeout,
        )
        response.raise_for_status()
        raw_content = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    else:
        raise ValueError(f"Unsupported LLM provider: {provider}")

    parsed = json.loads(raw_content)
    result = str(parsed.get("result", "needs_review")).strip().lower()
    if result not in VALID_RESULTS:
        result = "needs_review"

    summary = str(parsed.get("summary") or "Compliance evaluation completed.").strip()
    valid_chunk_ids = {m.chunk_id for m in matches}

    parsed_violations: list[DetectedViolationData] = []
    for item in parsed.get("violations") or []:
        chunk_id = item.get("policy_chunk_id")
        if chunk_id not in valid_chunk_ids:
            continue
        severity = str(item.get("severity", "medium")).strip().lower()
        if severity not in VALID_SEVERITIES:
            severity = "medium"
        description = str(item.get("description") or "").strip()
        if not description:
            continue
        recommendation = str(item.get("recommendation") or "").strip() or None
        parsed_violations.append(
            DetectedViolationData(
                policy_chunk_id=chunk_id,
                severity=severity,
                description=description,
                recommendation=recommendation or "Review and align proposal with the cited policy clause.",
            )
        )

    if parsed_violations and result == "compliant":
        result = "non_compliant"

    steps = [
        ("llm_evaluation", str(note).strip())
        for note in (parsed.get("reasoning") or [])
        if str(note).strip()
    ]
    return (result, summary, parsed_violations, steps)


def run_compliance_evaluation(
    db: Session,
    proposal: Proposal,
    top_k: int = 5,
    category: str | None = None,
    allow_llm_fallback: bool = True,
    parent_evaluation_id: str | None = None,
) -> ComplianceRunOutput:
    """Execute end-to-end compliance review and persist evaluation, violations, and steps."""
    start_time = time.perf_counter()
    provider, api_key, model_name = _resolve_llm_config()

    evaluation = Evaluation(
        proposal_id=proposal.id,
        parent_evaluation_id=parent_evaluation_id,
        status="running",
        model_name=model_name,
    )
    db.add(evaluation)
    db.flush()

    ordered_steps: list[tuple[str, str]] = []

    try:
        if not proposal.raw_text or not proposal.raw_text.strip():
            raise ValueError("Proposal has no readable text to evaluate")

        word_count = len(proposal.raw_text.split())
        ordered_steps.append(
            (
                "input_validation",
                f"Validated proposal '{proposal.title}' ({word_count} words) for compliance review.",
            )
        )

        query_text = "\n".join(
            part for part in (proposal.title, proposal.raw_text) if part
        )
        retrieval = retrieve_relevant_chunks(
            db=db,
            query_text=query_text,
            top_k=top_k,
            min_score=0.01,
            category=category,
        )

        if retrieval.matches:
            match_labels = "; ".join(
                f"{m.policy_name} ({m.section_ref or 'general'}, score={m.score})"
                for m in retrieval.matches
            )
            ordered_steps.append(
                (
                    "policy_retrieval",
                    f"Searched {retrieval.total_active_chunks} active policy chunk(s) and retrieved {len(retrieval.matches)} match(es): {match_labels}.",
                )
            )
        else:
            ordered_steps.append(
                (
                    "policy_retrieval",
                    f"Searched {retrieval.total_active_chunks} active policy chunk(s); 0 relevant matches found.",
                )
            )

        if provider in {"openai", "gemini"} and retrieval.matches:
            # Never fall back to keyword heuristics when an LLM is configured and fails.
            result, summary, violation_items, eval_steps = _call_llm_evaluator(
                provider=provider,
                api_key=api_key,
                model_name=model_name,
                proposal=proposal,
                matches=retrieval.matches,
            )
        else:
            if provider in {"openai", "gemini"} and not retrieval.matches:
                # Avoid unnecessary external LLM call when no policy evidence exists
                evaluation.model_name = FALLBACK_MODEL_NAME
            result, summary, violation_items, eval_steps = _evaluate_with_fallback(
                proposal=proposal,
                matches=retrieval.matches,
                total_active_chunks=retrieval.total_active_chunks,
                category=category,
            )

        ordered_steps.extend(eval_steps)
        ordered_steps.append(
            (
                "decision_summary",
                f"Final outcome: '{result}' with {len(violation_items)} violation(s). {summary}",
            )
        )

        clauses = split_proposal_into_clauses(proposal.raw_text)
        chunk_map = {m.chunk_id: m for m in retrieval.matches}
        impacts = compute_score_impacts([v.severity for v in violation_items])

        db_violations: list[Violation] = []
        for idx, v in enumerate(violation_items):
            matched_chunk = chunk_map.get(v.policy_chunk_id)
            matched_clause = match_violation_to_clause(
                clauses, v.description, recommendation=v.recommendation
            )
            citation = (
                f"{matched_chunk.policy_name} · {matched_chunk.section_ref}"
                if matched_chunk and matched_chunk.section_ref
                else (matched_chunk.policy_name if matched_chunk else "Policy Conflict")
            )
            confidence_val = (
                round(min(99.2, max(82.0, 84.0 + matched_chunk.score * 20.0)), 1)
                if matched_chunk
                else 90.0
            )
            db_violations.append(
                Violation(
                    evaluation_id=evaluation.id,
                    policy_chunk_id=v.policy_chunk_id,
                    severity=v.severity,
                    clause_id=matched_clause["id"] if matched_clause else None,
                    section=matched_clause["section"] if matched_clause else None,
                    title=f"{citation} Conflict"[:255],
                    original_text=matched_clause["text"] if matched_clause else None,
                    suggested_fix=v.recommendation,
                    confidence=confidence_val,
                    score_impact=impacts[idx] if idx < len(impacts) else 10,
                    review_status="open",
                    description=v.description,
                    recommendation=v.recommendation,
                )
            )
        if db_violations:
            db.add_all(db_violations)
            db.flush()

        viol_by_section: dict[str, Violation] = {}
        for dv in db_violations:
            if dv.clause_id and dv.clause_id not in viol_by_section:
                viol_by_section[dv.clause_id] = dv

        elapsed_ms = max(1, int((time.perf_counter() - start_time) * 1000))
        per_step_ms = max(12, elapsed_ms // max(1, len(ordered_steps)))

        viols_by_chunk: dict[str, list[Violation]] = {}
        for dv in db_violations:
            viols_by_chunk.setdefault(dv.policy_chunk_id, []).append(dv)

        avg_viol_confidence = (
            round(
                sum(float(v.confidence) for v in db_violations if v.confidence is not None)
                / max(1, sum(1 for v in db_violations if v.confidence is not None)),
                1,
            )
            if db_violations
            else None
        )

        def _match_step_evidence(step_content: str) -> tuple[RetrievedPolicyChunk | None, Violation | None]:
            c_lower = step_content.lower()
            step_tokens = set(tokenize(step_content))

            # 1. Exact section_ref or rule ID match (e.g., "R-01", "Corporate Policy 1.1 (R-01)").
            for m in retrieval.matches:
                ref = (m.section_ref or "").strip()
                if ref and ref.lower() in c_lower:
                    linked = viols_by_chunk.get(m.chunk_id, [None])[0]
                    return m, linked
                rule_ids = re.findall(r"\b[A-Z]+-\d+\b", ref)
                if any(re.search(rf"\b{re.escape(rid)}\b", step_content, re.IGNORECASE) for rid in rule_ids):
                    linked = viols_by_chunk.get(m.chunk_id, [None])[0]
                    return m, linked

            # 2. Match against a violation's description when the step references a conflict/check.
            best_viol: Violation | None = None
            best_viol_overlap = 0
            for dv in db_violations:
                v_tokens = set(tokenize(dv.description))
                overlap = len(step_tokens.intersection(v_tokens))
                if overlap > best_viol_overlap:
                    best_viol_overlap = overlap
                    best_viol = dv
            if best_viol is not None and best_viol_overlap >= 2:
                return chunk_map.get(best_viol.policy_chunk_id), best_viol

            # 3. Match against a retrieved chunk by token overlap.
            best_chunk: RetrievedPolicyChunk | None = None
            best_chunk_overlap = 0
            for m in retrieval.matches:
                m_tokens = set(tokenize(f"{m.section_ref or ''} {m.content}"))
                overlap = len(step_tokens.intersection(m_tokens))
                if overlap > best_chunk_overlap:
                    best_chunk_overlap = overlap
                    best_chunk = m
            if best_chunk is not None and best_chunk_overlap >= 2:
                linked = viols_by_chunk.get(best_chunk.chunk_id, [None])[0] if "violation" in c_lower else None
                return best_chunk, linked

            return None, None

        summary_verdict = (
            "compliant"
            if result == "compliant"
            else (
                "violation"
                if result == "non_compliant"
                else ("warning" if result in {"needs_review", "out_of_scope"} else "info")
            )
        )
        retrieved_refs = [format_policy_ref(m.policy_name, m.section_ref) for m in retrieval.matches]

        db_steps: list[ReasoningStep] = []
        for idx, (step_type, content) in enumerate(ordered_steps, start=1):
            if step_type == "input_validation":
                db_steps.append(
                    ReasoningStep(
                        evaluation_id=evaluation.id,
                        step_order=idx,
                        step_type=step_type,
                        clause_id=None,
                        violation_id=None,
                        section="Input Validation",
                        retrieved_doc=None,
                        verdict="info",
                        confidence=None,
                        latency_ms=per_step_ms,
                        rag_passage=None,
                        content=content,
                    )
                )
            elif step_type == "policy_retrieval":
                db_steps.append(
                    ReasoningStep(
                        evaluation_id=evaluation.id,
                        step_order=idx,
                        step_type=step_type,
                        clause_id=None,
                        violation_id=None,
                        section="Policy Retrieval",
                        retrieved_doc=(
                            f"{len(retrieval.matches)} matched policy chunk(s)"
                            if retrieval.matches
                            else "No matching policies"
                        ),
                        verdict="info" if retrieval.matches else "warning",
                        confidence=None,
                        latency_ms=per_step_ms,
                        rag_passage=(
                            "; ".join(retrieved_refs)[:500]
                            if retrieved_refs
                            else content[:500]
                        ),
                        content=content,
                    )
                )
            elif step_type in {"insufficient_evidence", "ambiguity_check"}:
                db_steps.append(
                    ReasoningStep(
                        evaluation_id=evaluation.id,
                        step_order=idx,
                        step_type=step_type,
                        clause_id=None,
                        violation_id=None,
                        section=f"Step {idx}",
                        retrieved_doc=None,
                        verdict="warning",
                        confidence=None,
                        latency_ms=per_step_ms,
                        rag_passage=content[:500],
                        content=content,
                    )
                )
            elif step_type == "decision_summary":
                db_steps.append(
                    ReasoningStep(
                        evaluation_id=evaluation.id,
                        step_order=idx,
                        step_type=step_type,
                        clause_id=None,
                        violation_id=None,
                        section="Decision Summary",
                        retrieved_doc=(
                            f"{len(db_violations)} violation(s)"
                            if db_violations
                            else "No violations"
                        ),
                        verdict=summary_verdict,
                        confidence=avg_viol_confidence,
                        latency_ms=per_step_ms,
                        rag_passage=summary[:500],
                        content=content,
                    )
                )
            else:
                matched_chunk, linked_viol = _match_step_evidence(content)
                if linked_viol is not None:
                    verdict = map_severity_to_ui(linked_viol.severity)
                    step_conf = linked_viol.confidence
                    clause_id = linked_viol.clause_id
                    viol_id = linked_viol.id
                    section = linked_viol.section or f"Step {idx}"
                else:
                    verdict = "compliant" if result == "compliant" else "info"
                    step_conf = (
                        round(min(99.2, max(60.0, 60.0 + matched_chunk.score * 40.0)), 1)
                        if matched_chunk is not None
                        else None
                    )
                    clause_id = None
                    viol_id = None
                    section = f"Step {idx}"

                db_steps.append(
                    ReasoningStep(
                        evaluation_id=evaluation.id,
                        step_order=idx,
                        step_type=step_type,
                        clause_id=clause_id,
                        violation_id=viol_id,
                        section=section,
                        retrieved_doc=(
                            format_policy_ref(matched_chunk.policy_name, matched_chunk.section_ref)[:255]
                            if matched_chunk is not None
                            else None
                        ),
                        verdict=verdict,
                        confidence=step_conf,
                        latency_ms=per_step_ms,
                        rag_passage=(matched_chunk.content[:500] if matched_chunk is not None else None),
                        content=content,
                    )
                )
        db.add_all(db_steps)

        score = (
            compute_compliance_score(db_violations)
            if result in {"compliant", "non_compliant"}
            else None
        )
        verification_hash = build_verification_hash(evaluation.id, proposal.id, score)
        agent_messages = build_default_agent_messages(
            proposal_title=proposal.title,
            clause_count=len(clauses),
            violation_count=len(db_violations),
            active_rule_count=retrieval.total_active_chunks,
            first_violation_id=db_violations[0].id if db_violations else None,
        )

        # Keep proposal regulations tags updated based on matched policies
        if retrieval.matches and not proposal.regulations:
            proposal.regulations = list(
                dict.fromkeys(
                    (m.policy_category or m.policy_name.split()[0])
                    for m in retrieval.matches
                )
            )[:6]

        evaluation.status = "completed"
        evaluation.result = result
        evaluation.original_result = result
        evaluation.compliance_score = score
        evaluation.original_score = score
        evaluation.review_complete = (result == "compliant" and len(db_violations) == 0)
        evaluation.verification_hash = verification_hash
        evaluation.agent_messages = agent_messages
        evaluation.summary = summary
        evaluation.duration_ms = elapsed_ms
        evaluation.completed_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(evaluation)
        for v in db_violations:
            db.refresh(v)
        for s in db_steps:
            db.refresh(s)

        return ComplianceRunOutput(
            evaluation=evaluation,
            violations=db_violations,
            reasoning_steps=db_steps,
        )

    except Exception as exc:
        safe_err = sanitize_error(exc)
        ordered_steps.append(("error", f"Evaluation failed: {safe_err}"))
        db_steps = [
            ReasoningStep(
                evaluation_id=evaluation.id,
                step_order=idx,
                step_type=step_type,
                content=content,
            )
            for idx, (step_type, content) in enumerate(ordered_steps, start=1)
        ]
        db.add_all(db_steps)

        evaluation.status = "failed"
        evaluation.result = None
        evaluation.compliance_score = None
        evaluation.error_message = safe_err
        evaluation.summary = "Evaluation failed due to a processing error."
        evaluation.duration_ms = max(1, int((time.perf_counter() - start_time) * 1000))
        evaluation.completed_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(evaluation)
        for s in db_steps:
            db.refresh(s)

        return ComplianceRunOutput(
            evaluation=evaluation,
            violations=[],
            reasoning_steps=db_steps,
        )
