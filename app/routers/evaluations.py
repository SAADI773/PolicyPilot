from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.compliance_agent import run_compliance_evaluation
from app.database import get_db
from app.dependencies import get_current_user
from app.models import (
    Evaluation,
    Policy,
    PolicyChunk,
    Proposal,
    ReasoningStep,
    User,
    Violation,
)
from app.routers.proposals import get_authorized_proposal
from app.schemas import (
    AuditLogRowResponse,
    ComplianceReportResponse,
    EvaluationDetailResponse,
    EvaluationRequest,
    EvaluationSummaryResponse,
    InlineEvaluateProposalRequest,
    ReasoningStepResponse,
    ViolationDecisionResponse,
    ViolationDecisionUpdate,
    ViolationResponse,
)
from app.services.compliance_helpers import (
    audit_status_label,
    build_clauses_with_violations,
    build_final_document_text,
    build_verification_hash,
    compute_compliance_score,
    ensure_agent_messages,
    format_relative_time,
    map_severity_to_ui,
    resolve_evaluation_score,
)

router = APIRouter(tags=["Evaluations"])


def _serialize_violation(
    viol: Violation,
    chunk: PolicyChunk,
    policy: Policy,
) -> ViolationResponse:
    ui_sev = map_severity_to_ui(viol.severity)
    review_status = viol.review_status if viol.review_status in {"open", "accepted", "edited", "rejected"} else "open"
    return ViolationResponse(
        id=viol.id,
        policy_chunk_id=viol.policy_chunk_id,
        policy_id=policy.id,
        policy_name=policy.name,
        section_ref=chunk.section_ref,
        severity=viol.severity,
        ui_severity=ui_sev,  # type: ignore[arg-type]
        clause_id=viol.clause_id,
        section=viol.section,
        title=viol.title or f"{policy.name} Conflict",
        original_text=viol.original_text,
        suggested_fix=viol.suggested_fix or viol.recommendation,
        source_snippet=chunk.content[:320],
        confidence=round(float(viol.confidence), 1) if viol.confidence is not None else 95.0,
        score_impact=int(viol.score_impact) if viol.score_impact is not None else 10,
        status=review_status,  # type: ignore[arg-type]
        edited_text=viol.edited_text,
        decision_note=viol.decision_note,
        description=viol.description,
        recommendation=viol.recommendation,
    )


def _build_evaluation_detail(
    db: Session,
    evaluation: Evaluation,
    proposal: Proposal | None,
) -> EvaluationDetailResponse:
    violation_rows = (
        db.query(Violation, PolicyChunk, Policy)
        .join(PolicyChunk, Violation.policy_chunk_id == PolicyChunk.id)
        .join(Policy, PolicyChunk.policy_id == Policy.id)
        .filter(Violation.evaluation_id == evaluation.id)
        .all()
    )
    raw_violations = [v for v, _, _ in violation_rows]
    violations = [_serialize_violation(v, c, p) for v, c, p in violation_rows]

    steps = (
        db.query(ReasoningStep)
        .filter(ReasoningStep.evaluation_id == evaluation.id)
        .order_by(ReasoningStep.step_order.asc())
        .all()
    )

    score = resolve_evaluation_score(evaluation, raw_violations)
    v_hash = evaluation.verification_hash or build_verification_hash(
        evaluation.id, evaluation.proposal_id, score
    )
    clauses = build_clauses_with_violations(
        proposal.raw_text if proposal else None, violations
    )

    return EvaluationDetailResponse(
        id=evaluation.id,
        proposal_id=evaluation.proposal_id,
        proposal_title=proposal.title if proposal else None,
        status=evaluation.status,
        result=evaluation.result,
        compliance_score=score,
        verification_hash=v_hash,
        summary=evaluation.summary,
        model_name=evaluation.model_name,
        duration_ms=evaluation.duration_ms,
        error_message=evaluation.error_message,
        created_at=evaluation.created_at,
        completed_at=evaluation.completed_at,
        violation_count=len(violations),
        clauses=clauses,
        agent_messages=ensure_agent_messages(evaluation.agent_messages),
        violations=violations,
        reasoning_steps=[ReasoningStepResponse.model_validate(s) for s in steps],
    )


@router.post(
    "/proposals/{proposal_id}/evaluate",
    response_model=EvaluationDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def evaluate_proposal(
    proposal_id: str,
    options: EvaluationRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proposal = get_authorized_proposal(proposal_id, current_user, db)
    eval_options = options or EvaluationRequest()

    output = run_compliance_evaluation(
        db=db,
        proposal=proposal,
        top_k=eval_options.top_k,
        category=eval_options.category,
    )
    detail = _build_evaluation_detail(db, output.evaluation, proposal)
    if output.evaluation.status == "failed":
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=jsonable_encoder(detail),
        )
    return detail


@router.post(
    "/proposals/evaluate",
    response_model=EvaluationDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def evaluate_proposal_inline(
    payload: InlineEvaluateProposalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Frontend-friendly single-call evaluate endpoint (accepts proposal_id OR inline raw_text)."""
    if payload.proposal_id:
        proposal = get_authorized_proposal(payload.proposal_id, current_user, db)
    else:
        if not payload.raw_text or not payload.raw_text.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Provide either proposal_id or non-empty raw_text",
            )
        proposal = Proposal(
            user_id=current_user.id,
            title=(payload.title or "Uploaded Document Review").strip()[:255],
            counterparty=(payload.counterparty or "Team Review").strip()[:255],
            author="Worker Agent",
            raw_text=payload.raw_text.strip(),
            source_filename=None,
            structured_data={
                "source_type": "inline_evaluate",
                "char_count": len(payload.raw_text.strip()),
                "word_count": len(payload.raw_text.strip().split()),
            },
        )
        db.add(proposal)
        db.commit()
        db.refresh(proposal)

    output = run_compliance_evaluation(
        db=db,
        proposal=proposal,
        top_k=payload.top_k,
        category=payload.category,
    )
    detail = _build_evaluation_detail(db, output.evaluation, proposal)
    if output.evaluation.status == "failed":
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=jsonable_encoder(detail),
        )
    return detail


@router.get("/evaluations", response_model=list[EvaluationSummaryResponse])
def list_evaluations(
    proposal_id: str | None = Query(default=None),
    result: str | None = Query(default=None),
    eval_status: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Evaluation, Proposal).join(
        Proposal, Evaluation.proposal_id == Proposal.id
    )

    if current_user.role != "admin":
        query = query.filter(Proposal.user_id == current_user.id)

    if proposal_id:
        query = query.filter(Evaluation.proposal_id == proposal_id)
    if result:
        query = query.filter(Evaluation.result == result)
    if eval_status:
        query = query.filter(Evaluation.status == eval_status)

    rows = query.order_by(Evaluation.created_at.desc()).all()
    if not rows:
        return []

    eval_ids = [ev.id for ev, _ in rows]
    violation_counts = dict(
        db.query(Violation.evaluation_id, func.count(Violation.id))
        .filter(Violation.evaluation_id.in_(eval_ids))
        .group_by(Violation.evaluation_id)
        .all()
    )

    return [
        EvaluationSummaryResponse(
            id=ev.id,
            proposal_id=ev.proposal_id,
            proposal_title=prop.title,
            status=ev.status,
            result=ev.result,
            compliance_score=resolve_evaluation_score(ev),
            verification_hash=ev.verification_hash
            or build_verification_hash(
                ev.id,
                ev.proposal_id,
                resolve_evaluation_score(ev),
            ),
            summary=ev.summary,
            model_name=ev.model_name,
            duration_ms=ev.duration_ms,
            error_message=ev.error_message,
            created_at=ev.created_at,
            completed_at=ev.completed_at,
            violation_count=violation_counts.get(ev.id, 0),
        )
        for ev, prop in rows
    ]


@router.get("/evaluations/{evaluation_id}", response_model=EvaluationDetailResponse)
def get_evaluation(
    evaluation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Evaluation, Proposal)
        .join(Proposal, Evaluation.proposal_id == Proposal.id)
        .filter(Evaluation.id == evaluation_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation not found",
        )

    evaluation, proposal = row
    if proposal.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this evaluation",
        )

    return _build_evaluation_detail(db, evaluation, proposal)


@router.patch("/violations/{violation_id}", response_model=ViolationDecisionResponse)
def update_violation_decision(
    violation_id: str,
    payload: ViolationDecisionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Violation, Evaluation, Proposal, PolicyChunk, Policy)
        .join(Evaluation, Violation.evaluation_id == Evaluation.id)
        .join(Proposal, Evaluation.proposal_id == Proposal.id)
        .join(PolicyChunk, Violation.policy_chunk_id == PolicyChunk.id)
        .join(Policy, PolicyChunk.policy_id == Policy.id)
        .filter(Violation.id == violation_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Violation not found",
        )

    violation, evaluation, proposal, chunk, policy = row
    if proposal.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to update this violation",
        )

    violation.review_status = payload.status
    if payload.status == "open":
        violation.edited_text = None
        violation.decision_note = None
    elif payload.status == "edited":
        violation.edited_text = (payload.edited_text or "").strip() or violation.suggested_fix
        violation.decision_note = payload.decision_note
    elif payload.status == "rejected":
        violation.decision_note = payload.decision_note

    all_violations = (
        db.query(Violation).filter(Violation.evaluation_id == evaluation.id).all()
    )
    new_score = compute_compliance_score(all_violations)
    evaluation.compliance_score = new_score
    evaluation.verification_hash = build_verification_hash(
        evaluation.id, evaluation.proposal_id, new_score
    )
    if all_violations and all(v.review_status in {"accepted", "edited"} for v in all_violations):
        evaluation.result = "compliant"

    db.commit()
    db.refresh(violation)
    db.refresh(evaluation)

    return ViolationDecisionResponse(
        violation=_serialize_violation(violation, chunk, policy),
        evaluation_id=evaluation.id,
        compliance_score=new_score,
        result=evaluation.result,
    )


@router.post(
    "/evaluations/{evaluation_id}/accept-all",
    response_model=EvaluationDetailResponse,
)
def accept_all_fixes(
    evaluation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Evaluation, Proposal)
        .join(Proposal, Evaluation.proposal_id == Proposal.id)
        .filter(Evaluation.id == evaluation_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation not found",
        )

    evaluation, proposal = row
    if proposal.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to update this evaluation",
        )

    violations = (
        db.query(Violation).filter(Violation.evaluation_id == evaluation.id).all()
    )
    for v in violations:
        if v.review_status == "open":
            v.review_status = "accepted"

    new_score = compute_compliance_score(violations)
    evaluation.compliance_score = new_score
    evaluation.verification_hash = build_verification_hash(
        evaluation.id, evaluation.proposal_id, new_score
    )
    if violations and all(v.review_status in {"accepted", "edited"} for v in violations):
        evaluation.result = "compliant"

    db.commit()
    db.refresh(evaluation)
    return _build_evaluation_detail(db, evaluation, proposal)


@router.get("/evaluations/{evaluation_id}/report", response_model=ComplianceReportResponse)
def get_compliance_report(
    evaluation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    detail = get_evaluation(evaluation_id=evaluation_id, current_user=current_user, db=db)
    final_doc = build_final_document_text(detail.clauses, detail.violations)
    return ComplianceReportResponse(
        evaluationId=detail.id,
        proposalId=detail.proposal_id,
        title=detail.proposal_title or "Compliance Review",
        complianceScore=detail.compliance_score,
        result=detail.result,
        verificationHash=detail.verification_hash or build_verification_hash(detail.id, detail.proposal_id, detail.compliance_score),
        timestamp=datetime.now(timezone.utc).isoformat(),
        clausesAudited=len(detail.clauses),
        clauses=detail.clauses,
        violationsSummary=detail.violations,
        finalDocument=final_doc,
    )


@router.get("/audit-logs", response_model=list[AuditLogRowResponse])
def list_audit_logs(
    framework: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Evaluation, Proposal, User)
        .join(Proposal, Evaluation.proposal_id == Proposal.id)
        .join(User, Proposal.user_id == User.id)
    )
    if current_user.role != "admin":
        query = query.filter(Proposal.user_id == current_user.id)

    rows = query.order_by(Evaluation.created_at.desc()).limit(100).all()
    if not rows:
        return []

    eval_ids = [ev.id for ev, _, _ in rows]
    viol_counts = dict(
        db.query(Violation.evaluation_id, func.count(Violation.id))
        .filter(Violation.evaluation_id.in_(eval_ids))
        .group_by(Violation.evaluation_id)
        .all()
    )

    fw_filter = (framework or "").strip().upper()
    out: list[AuditLogRowResponse] = []
    for ev, prop, owner in rows:
        frameworks = list(prop.regulations or ["Internal"])
        if fw_filter and fw_filter != "ALL":
            if not any(fw_filter in fw.upper() for fw in frameworks):
                continue
        score = resolve_evaluation_score(ev)
        status_label = audit_status_label(ev.status, ev.result)
        reviewer = owner.full_name or owner.email.split("@")[0].replace(".", " ").title()
        out.append(
            AuditLogRowResponse(
                id=prop.id,
                evaluation_id=ev.id,
                proposal_id=prop.id,
                title=prop.title,
                category=prop.counterparty or "Custom Document",
                frameworks=frameworks,
                score=score,
                status=status_label,
                updated=format_relative_time(ev.completed_at or ev.created_at),
                reviewer=reviewer,
                hash=ev.verification_hash or build_verification_hash(ev.id, prop.id, score),
                violation_count=viol_counts.get(ev.id, 0),
                created_at=ev.created_at,
            )
        )
    return out
