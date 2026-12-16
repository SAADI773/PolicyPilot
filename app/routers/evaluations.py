from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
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
    EvaluationDetailResponse,
    EvaluationRequest,
    EvaluationSummaryResponse,
    ReasoningStepResponse,
    ViolationResponse,
)

router = APIRouter(tags=["Evaluations"])


def _build_evaluation_detail(
    db: Session,
    evaluation: Evaluation,
    proposal_title: str | None,
) -> EvaluationDetailResponse:
    violation_rows = (
        db.query(Violation, PolicyChunk, Policy)
        .join(PolicyChunk, Violation.policy_chunk_id == PolicyChunk.id)
        .join(Policy, PolicyChunk.policy_id == Policy.id)
        .filter(Violation.evaluation_id == evaluation.id)
        .all()
    )
    violations = [
        ViolationResponse(
            id=viol.id,
            policy_chunk_id=viol.policy_chunk_id,
            policy_id=policy.id,
            policy_name=policy.name,
            section_ref=chunk.section_ref,
            severity=viol.severity,
            description=viol.description,
            recommendation=viol.recommendation,
        )
        for viol, chunk, policy in violation_rows
    ]

    steps = (
        db.query(ReasoningStep)
        .filter(ReasoningStep.evaluation_id == evaluation.id)
        .order_by(ReasoningStep.step_order.asc())
        .all()
    )

    return EvaluationDetailResponse(
        id=evaluation.id,
        proposal_id=evaluation.proposal_id,
        proposal_title=proposal_title,
        status=evaluation.status,
        result=evaluation.result,
        summary=evaluation.summary,
        model_name=evaluation.model_name,
        duration_ms=evaluation.duration_ms,
        error_message=evaluation.error_message,
        created_at=evaluation.created_at,
        completed_at=evaluation.completed_at,
        violation_count=len(violations),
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
    return _build_evaluation_detail(db, output.evaluation, proposal.title)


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

    return _build_evaluation_detail(db, evaluation, proposal.title)
