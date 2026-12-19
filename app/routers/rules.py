from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models import Policy, PolicyChunk, User
from app.routers.policies import search_policies
from app.schemas import (
    RegulationItemResponse,
    RegulationPassageResponse,
    RegulationRuleCreateRequest,
    RegulationRuleUpdateRequest,
    SemanticSearchResultResponse,
)

router = APIRouter(prefix="/rules", tags=["Rules (Frontend Alias)"])


def _policy_to_regulation(
    policy: Policy,
    chunks: list[PolicyChunk],
) -> RegulationItemResponse:
    updated_dt = policy.updated_at or policy.created_at
    last_updated = updated_dt.strftime("%Y-%m-%d") if updated_dt else ""
    code = policy.code or f"{policy.name[:16].upper().replace(' ', '-')}"
    passages = [
        RegulationPassageResponse(
            id=c.id,
            article=c.section_ref or f"{code} §{c.chunk_index + 1}",
            title=c.title or c.section_ref or policy.name,
            text=c.content,
            keywords=c.keywords or [],
            compliantTemplate=c.compliant_template or c.content,
            rationale=c.rationale or f"Required by {policy.name}.",
        )
        for c in chunks
    ]
    return RegulationItemResponse(
        id=policy.id,
        code=code,
        title=policy.name,
        category=policy.category or "Internal Corporate Policy",
        chunks=max(len(chunks), sum(len(c.content) for c in chunks) // 4),
        lastUpdated=last_updated,
        status="Active" if policy.is_active else "Paused",
        tags=policy.tags or ([policy.category] if policy.category else ["Policy"]),
        passages=passages,
    )


@router.get("", response_model=list[RegulationItemResponse])
def list_rules(
    include_inactive: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Policy)
    if current_user.role != "admin" and not include_inactive:
        query = query.filter(Policy.is_active.is_(True))
    elif current_user.role != "admin":
        # Reviewers only see active policies in standard Knowledge Base
        query = query.filter(Policy.is_active.is_(True))
    elif not include_inactive:
        query = query.filter(Policy.is_active.is_(True))

    policies = query.order_by(Policy.created_at.desc()).all()
    if not policies:
        return []

    policy_ids = [p.id for p in policies]
    chunk_rows = (
        db.query(PolicyChunk)
        .filter(PolicyChunk.policy_id.in_(policy_ids))
        .order_by(PolicyChunk.chunk_index.asc())
        .all()
    )
    chunks_by_policy: dict[str, list[PolicyChunk]] = {}
    for c in chunk_rows:
        chunks_by_policy.setdefault(c.policy_id, []).append(c)

    return [_policy_to_regulation(p, chunks_by_policy.get(p.id, [])) for p in policies]


@router.get("/search", response_model=list[SemanticSearchResultResponse])
def search_rules(
    q: str = Query(default="", max_length=1000),
    top_k: int = Query(default=10, ge=1, le=50),
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return search_policies(q=q, top_k=top_k, category=category, _current_user=current_user, db=db)


@router.post("", response_model=RegulationItemResponse, status_code=status.HTTP_201_CREATED)
def create_rule(
    payload: RegulationRuleCreateRequest,
    _admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    code = (payload.code or f"CUSTOM-POL").strip().upper()
    policy = Policy(
        code=code,
        name=payload.title.strip(),
        category=payload.category.strip(),
        version="1.0",
        tags=payload.tags,
        is_active=(payload.status == "Active"),
    )
    db.add(policy)
    db.flush()

    chunk = PolicyChunk(
        policy_id=policy.id,
        section_ref=f"{code} §1.1",
        title=payload.title.strip(),
        content=payload.rule_text.strip(),
        keywords=[k.strip() for k in payload.keywords if k.strip()] or ["unencrypted", "without consent"],
        compliant_template=(payload.compliant_template or payload.rule_text).strip(),
        rationale=(payload.rationale or f"Violates {payload.title.strip()} compliance requirements.").strip(),
        chunk_index=0,
    )
    db.add(chunk)
    db.commit()
    db.refresh(policy)
    db.refresh(chunk)
    return _policy_to_regulation(policy, [chunk])


@router.patch("/{rule_id}", response_model=RegulationItemResponse)
def update_rule(
    rule_id: str,
    payload: RegulationRuleUpdateRequest,
    _admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == rule_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    if payload.code is not None:
        policy.code = payload.code.strip().upper()
    if payload.title is not None:
        policy.name = payload.title.strip()
    if payload.category is not None:
        policy.category = payload.category.strip()
    if payload.tags is not None:
        policy.tags = payload.tags
    if payload.status is not None:
        policy.is_active = payload.status == "Active"
    elif payload.is_active is not None:
        policy.is_active = payload.is_active

    db.commit()
    db.refresh(policy)
    chunks = (
        db.query(PolicyChunk)
        .filter(PolicyChunk.policy_id == policy.id)
        .order_by(PolicyChunk.chunk_index.asc())
        .all()
    )
    return _policy_to_regulation(policy, chunks)


@router.patch("/{rule_id}/toggle", response_model=RegulationItemResponse)
def toggle_rule_status(
    rule_id: str,
    _admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == rule_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    policy.is_active = not policy.is_active
    db.commit()
    db.refresh(policy)
    chunks = (
        db.query(PolicyChunk)
        .filter(PolicyChunk.policy_id == policy.id)
        .order_by(PolicyChunk.chunk_index.asc())
        .all()
    )
    return _policy_to_regulation(policy, chunks)


@router.delete("/{rule_id}", response_model=RegulationItemResponse)
def delete_rule(
    rule_id: str,
    _admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == rule_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    policy.is_active = False
    db.commit()
    db.refresh(policy)
    chunks = (
        db.query(PolicyChunk)
        .filter(PolicyChunk.policy_id == policy.id)
        .order_by(PolicyChunk.chunk_index.asc())
        .all()
    )
    return _policy_to_regulation(policy, chunks)
