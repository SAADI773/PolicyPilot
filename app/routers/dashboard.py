from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Evaluation, Policy, PolicyChunk, Proposal, User, Violation
from app.routers.evaluations import list_audit_logs
from app.schemas import (
    DashboardSummaryResponse,
    TrendPointResponse,
    ViolationBreakdownItem,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

_DONUT_COLORS = ["#F43F5E", "#6366F1", "#F59E0B", "#10B981", "#8B5CF6"]


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    eval_query = db.query(Evaluation, Proposal).join(
        Proposal, Evaluation.proposal_id == Proposal.id
    )
    if current_user.role != "admin":
        eval_query = eval_query.filter(Proposal.user_id == current_user.id)

    rows = eval_query.order_by(Evaluation.created_at.asc()).all()
    total_reviewed = len(rows)

    scores: list[int] = []
    durations: list[int] = []
    compliant_count = 0
    trend_buckets: dict[str, list[int]] = {}

    for ev, _ in rows:
        if ev.result == "compliant":
            compliant_count += 1
        if (
            ev.status != "failed"
            and ev.result in {"compliant", "non_compliant"}
            and ev.compliance_score is not None
        ):
            score = int(ev.compliance_score)
            scores.append(score)
            day_label = ev.created_at.strftime("%b %d") if ev.created_at else "Today"
            trend_buckets.setdefault(day_label, []).append(score)
        if ev.duration_ms:
            durations.append(int(ev.duration_ms))

    compliance_rate = round((compliant_count / total_reviewed) * 100, 1) if total_reviewed else 0.0
    avg_review_sec = round((sum(durations) / len(durations)) / 1000.0, 2) if durations else 0.0

    eval_ids = [ev.id for ev, _ in rows]
    violations_caught = 0
    breakdown_items: list[ViolationBreakdownItem] = []

    if eval_ids:
        viol_rows = (
            db.query(Violation, Policy)
            .join(PolicyChunk, Violation.policy_chunk_id == PolicyChunk.id)
            .join(Policy, PolicyChunk.policy_id == Policy.id)
            .filter(Violation.evaluation_id.in_(eval_ids))
            .all()
        )
        violations_caught = len(viol_rows)
        cat_counts: Counter[str] = Counter(
            (p.category or p.name) for _, p in viol_rows
        )
        for idx, (label, count) in enumerate(cat_counts.most_common(5)):
            pct = round((count / max(1, violations_caught)) * 100, 1)
            breakdown_items.append(
                ViolationBreakdownItem(
                    label=label,
                    count=count,
                    pct=pct,
                    color=_DONUT_COLORS[idx % len(_DONUT_COLORS)],
                )
            )

    active_rules_count = (
        db.query(func.count(Policy.id)).filter(Policy.is_active.is_(True)).scalar() or 0
    )
    trend_data = [
        TrendPointResponse(
            label=label,
            score=round(sum(vals) / len(vals), 1),
            count=len(vals),
        )
        for label, vals in list(trend_buckets.items())[-14:]
    ]

    recent = list_audit_logs(framework=None, current_user=current_user, db=db)[:6]

    return DashboardSummaryResponse(
        proposals_reviewed=total_reviewed,
        compliance_rate=compliance_rate,
        violations_caught=violations_caught,
        avg_review_time_seconds=avg_review_sec,
        active_rules_count=active_rules_count,
        trend_data=trend_data,
        violation_breakdown=breakdown_items,
        recent_proposals=recent,
    )
