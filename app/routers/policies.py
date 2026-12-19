from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models import Policy, PolicyChunk, User, Violation
from app.schemas import (
    PolicyChunkResponse,
    PolicyCreate,
    PolicyDetailResponse,
    PolicySummaryResponse,
    PolicyUpdate,
    SemanticSearchResultResponse,
)
from app.services.chunking import split_policy_text
from app.services.retrieval import retrieve_relevant_chunks

router = APIRouter(prefix="/policies", tags=["Policies"])


def _bump_version(version: str) -> str:
    """Increment the final numeric segment of a version string (e.g., 1.0 -> 1.1)."""
    parts = version.rsplit(".", 1)
    if len(parts) == 2 and parts[1].isdigit():
        candidate = f"{parts[0]}.{int(parts[1]) + 1}"
        if len(candidate) <= 20:
            return candidate
    if version.isdigit():
        candidate = str(int(version) + 1)
        if len(candidate) <= 20:
            return candidate
    candidate = f"{version[:17]}.1"
    return candidate[:20]


def _build_policy_detail(
    policy: Policy,
    chunks: list[PolicyChunk],
    archived_previous_policy_id: str | None = None,
) -> PolicyDetailResponse:
    return PolicyDetailResponse(
        id=policy.id,
        code=policy.code,
        name=policy.name,
        category=policy.category,
        version=policy.version,
        tags=policy.tags,
        effective_date=policy.effective_date,
        is_active=policy.is_active,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
        chunk_count=len(chunks),
        chunks=[PolicyChunkResponse.model_validate(c) for c in chunks],
        archived_previous_policy_id=archived_previous_policy_id,
    )


def _create_policy_chunks(
    db: Session,
    policy_id: str,
    content: str,
    chunk_size: int,
    keywords: list[str] | None = None,
    compliant_template: str | None = None,
    rationale: str | None = None,
    title: str | None = None,
) -> list[PolicyChunk]:
    chunk_items = split_policy_text(content, max_chars=chunk_size)
    db_chunks = [
        PolicyChunk(
            policy_id=policy_id,
            section_ref=item.section_ref,
            title=title or item.section_ref,
            content=item.content,
            keywords=keywords,
            compliant_template=compliant_template,
            rationale=rationale,
            chunk_index=item.chunk_index,
        )
        for item in chunk_items
    ]
    db.add_all(db_chunks)
    return db_chunks


@router.post(
    "",
    response_model=PolicyDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_policy(
    policy_data: PolicyCreate,
    _admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    policy = Policy(
        name=policy_data.name,
        code=policy_data.code,
        category=policy_data.category,
        version=policy_data.version,
        tags=policy_data.tags,
        effective_date=policy_data.effective_date,
        is_active=policy_data.is_active,
    )
    db.add(policy)
    db.flush()

    chunks = _create_policy_chunks(
        db=db,
        policy_id=policy.id,
        content=policy_data.content,
        chunk_size=policy_data.chunk_size,
        keywords=policy_data.keywords,
        compliant_template=policy_data.compliant_template,
        rationale=policy_data.rationale,
        title=policy_data.name,
    )
    db.commit()
    db.refresh(policy)
    for chunk in chunks:
        db.refresh(chunk)

    return _build_policy_detail(policy, chunks)


@router.get("", response_model=list[PolicySummaryResponse])
def list_policies(
    category: str | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Policy)

    # Reviewers can only view active policies
    if current_user.role != "admin" or not include_inactive:
        query = query.filter(Policy.is_active.is_(True))

    if category:
        query = query.filter(Policy.category == category.strip())

    policies = query.order_by(Policy.created_at.desc()).all()
    if not policies:
        return []

    policy_ids = [p.id for p in policies]
    counts = dict(
        db.query(PolicyChunk.policy_id, func.count(PolicyChunk.id))
        .filter(PolicyChunk.policy_id.in_(policy_ids))
        .group_by(PolicyChunk.policy_id)
        .all()
    )

    return [
        PolicySummaryResponse(
            id=p.id,
            code=p.code,
            name=p.name,
            category=p.category,
            version=p.version,
            tags=p.tags,
            effective_date=p.effective_date,
            is_active=p.is_active,
            created_at=p.created_at,
            updated_at=p.updated_at,
            chunk_count=counts.get(p.id, 0),
        )
        for p in policies
    ]


@router.get("/search", response_model=list[SemanticSearchResultResponse])
def search_policies(
    q: str = Query(default="", max_length=1000),
    top_k: int = Query(default=10, ge=1, le=50),
    category: str | None = Query(default=None),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query_str = q.strip()
    if not query_str:
        return []

    retrieval = retrieve_relevant_chunks(
        db=db,
        query_text=query_str,
        top_k=top_k,
        min_score=0.01,
        category=category,
    )
    if not retrieval.matches:
        return []

    chunk_ids = [m.chunk_id for m in retrieval.matches]
    chunk_rows = {
        c.id: c
        for c in db.query(PolicyChunk).filter(PolicyChunk.id.in_(chunk_ids)).all()
    }
    policy_ids = list({m.policy_id for m in retrieval.matches})
    policy_rows = {
        p.id: p for p in db.query(Policy).filter(Policy.id.in_(policy_ids)).all()
    }

    results: list[SemanticSearchResultResponse] = []
    for m in retrieval.matches:
        c = chunk_rows.get(m.chunk_id)
        p = policy_rows.get(m.policy_id)
        similarity_pct = round(min(99.5, max(50.0, 74.0 + m.score * 25.0)), 1)
        results.append(
            SemanticSearchResultResponse(
                id=m.chunk_id,
                policy_id=m.policy_id,
                regCode=(p.code if p and p.code else m.policy_name),
                regTitle=m.policy_name,
                article=m.section_ref or f"{m.policy_name} v{m.policy_version}",
                title=(c.title if c and c.title else (m.section_ref or m.policy_name)),
                text=m.content,
                keywords=(c.keywords if c and c.keywords else m.matched_terms),
                compliantTemplate=(c.compliant_template if c else None),
                rationale=(c.rationale if c else None),
                similarity=similarity_pct,
                matched_terms=m.matched_terms,
            )
        )
    return results


@router.get("/{policy_id}", response_model=PolicyDetailResponse)
def get_policy(
    policy_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy or (not policy.is_active and current_user.role != "admin"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Policy not found",
        )

    chunks = (
        db.query(PolicyChunk)
        .filter(PolicyChunk.policy_id == policy.id)
        .order_by(PolicyChunk.chunk_index.asc())
        .all()
    )
    return _build_policy_detail(policy, chunks)


@router.patch("/{policy_id}", response_model=PolicyDetailResponse)
def update_policy(
    policy_id: str,
    updates: PolicyUpdate,
    _admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Policy not found",
        )

    provided_fields = updates.model_fields_set - {"chunk_size"}
    if not provided_fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update fields provided",
        )

    archived_previous_id: str | None = None

    if updates.content is not None:
        has_referenced_chunks = (
            db.query(Violation.id)
            .join(PolicyChunk, Violation.policy_chunk_id == PolicyChunk.id)
            .filter(PolicyChunk.policy_id == policy.id)
            .first()
            is not None
        )

        if has_referenced_chunks:
            # Preserve history: deactivate old policy so referenced chunks stay intact
            policy.is_active = False
            archived_previous_id = policy.id

            new_version = (
                updates.version
                if updates.version is not None
                else _bump_version(policy.version)
            )
            new_policy = Policy(
                name=updates.name if updates.name is not None else policy.name,
                category=(
                    updates.category
                    if "category" in updates.model_fields_set
                    else policy.category
                ),
                version=new_version,
                effective_date=(
                    updates.effective_date
                    if "effective_date" in updates.model_fields_set
                    else policy.effective_date
                ),
                is_active=(
                    updates.is_active if updates.is_active is not None else True
                ),
            )
            db.add(new_policy)
            db.flush()

            chunks = _create_policy_chunks(
                db=db,
                policy_id=new_policy.id,
                content=updates.content,
                chunk_size=updates.chunk_size,
            )
            db.commit()
            db.refresh(new_policy)
            for chunk in chunks:
                db.refresh(chunk)

            return _build_policy_detail(
                new_policy,
                chunks,
                archived_previous_policy_id=archived_previous_id,
            )

        # Safe to replace chunks in-place because no evaluations reference them
        db.query(PolicyChunk).filter(PolicyChunk.policy_id == policy.id).delete()
        db.flush()
        chunks = _create_policy_chunks(
            db=db,
            policy_id=policy.id,
            content=updates.content,
            chunk_size=updates.chunk_size,
        )
    else:
        chunks = (
            db.query(PolicyChunk)
            .filter(PolicyChunk.policy_id == policy.id)
            .order_by(PolicyChunk.chunk_index.asc())
            .all()
        )

    if updates.name is not None:
        policy.name = updates.name
    if "code" in updates.model_fields_set:
        policy.code = updates.code
    if "category" in updates.model_fields_set:
        policy.category = updates.category
    if "tags" in updates.model_fields_set:
        policy.tags = updates.tags
    if updates.version is not None:
        policy.version = updates.version
    if "effective_date" in updates.model_fields_set:
        policy.effective_date = updates.effective_date
    if updates.is_active is not None:
        policy.is_active = updates.is_active

    db.commit()
    db.refresh(policy)
    for chunk in chunks:
        db.refresh(chunk)

    return _build_policy_detail(policy, chunks)


@router.delete("/{policy_id}", response_model=PolicySummaryResponse)
def deactivate_policy(
    policy_id: str,
    _admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Policy not found",
        )

    # Soft-deactivate to preserve history and chunks referenced by past evaluations
    policy.is_active = False
    db.commit()
    db.refresh(policy)

    chunk_count = (
        db.query(func.count(PolicyChunk.id))
        .filter(PolicyChunk.policy_id == policy.id)
        .scalar()
        or 0
    )

    return PolicySummaryResponse(
        id=policy.id,
        code=policy.code,
        name=policy.name,
        category=policy.category,
        version=policy.version,
        tags=policy.tags,
        effective_date=policy.effective_date,
        is_active=policy.is_active,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
        chunk_count=chunk_count,
    )
