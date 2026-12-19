from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Policy, Proposal, User
from app.schemas import (
    AccountProfileResponse,
    AccountProfileUpdate,
    UsageMetricResponse,
    UsageSummaryResponse,
)

router = APIRouter(tags=["Account & Usage"])


def _to_account_profile(user: User) -> AccountProfileResponse:
    default_name = user.email.split("@")[0].replace(".", " ").replace("_", " ").title()
    return AccountProfileResponse(
        id=user.id,
        fullName=user.full_name or default_name,
        email=user.email,
        role=user.role.title(),
        organization=user.organization or "PolicyPilot Workspace",
        plan=user.plan or "Team Pro",
    )


@router.get("/account", response_model=AccountProfileResponse)
def get_account(current_user: User = Depends(get_current_user)):
    return _to_account_profile(current_user)


@router.patch("/account", response_model=AccountProfileResponse)
def update_account(
    payload: AccountProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    new_name = payload.fullName if payload.fullName is not None else payload.full_name
    if new_name is not None:
        current_user.full_name = new_name.strip() or None
    if payload.organization is not None:
        current_user.organization = payload.organization.strip() or None
    if payload.plan is not None and payload.plan.strip():
        current_user.plan = payload.plan.strip()[:50]

    db.commit()
    db.refresh(current_user)
    return _to_account_profile(current_user)


@router.get("/usage", response_model=UsageSummaryResponse)
def get_usage(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    prop_query = db.query(func.count(Proposal.id)).filter(Proposal.created_at >= month_start)
    if current_user.role != "admin":
        prop_query = prop_query.filter(Proposal.user_id == current_user.id)
    proposals_checked = prop_query.scalar() or 0

    active_rules = (
        db.query(func.count(Policy.id)).filter(Policy.is_active.is_(True)).scalar() or 0
    )
    reviewer_seats = db.query(func.count(User.id)).scalar() or 1
    rewrite_credits = int(current_user.monthly_rewrite_credits_used or 0)

    return UsageSummaryResponse(
        plan=current_user.plan or "Team Pro",
        status="In Good Standing",
        metrics=[
            UsageMetricResponse(
                id="proposals",
                label="Proposals Checked (Monthly)",
                used=proposals_checked,
                limit=500,
                unit="proposals",
            ),
            UsageMetricResponse(
                id="rewrites",
                label="AI Rewrite Credits",
                used=rewrite_credits,
                limit=2000,
                unit="credits",
            ),
            UsageMetricResponse(
                id="rules",
                label="Active Compliance Rules",
                used=active_rules,
                limit=50,
                unit="rules",
            ),
            UsageMetricResponse(
                id="seats",
                label="Team Reviewer Seats",
                used=reviewer_seats,
                limit=10,
                unit="seats",
            ),
        ],
    )
