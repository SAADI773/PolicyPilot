from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Proposal, User
from app.schemas import (
    PolicyChunkMatchResponse,
    ProposalCreate,
    ProposalDetailResponse,
    ProposalMatchesResponse,
    ProposalSummaryResponse,
)
from app.services.document_parser import DocumentValidationError, parse_uploaded_document
from app.services.retrieval import retrieve_relevant_chunks

router = APIRouter(prefix="/proposals", tags=["Proposals"])


def get_authorized_proposal(
    proposal_id: str,
    current_user: User,
    db: Session,
) -> Proposal:
    """Fetch a proposal and enforce owner-or-admin access."""
    proposal = db.query(Proposal).filter(Proposal.id == proposal_id).first()
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found",
        )

    if proposal.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this proposal",
        )

    return proposal


@router.post(
    "",
    response_model=ProposalDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_proposal(
    proposal_data: ProposalCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    structured = proposal_data.structured_data
    if structured is None:
        structured = {
            "source_type": "text",
            "char_count": len(proposal_data.raw_text),
            "word_count": len(proposal_data.raw_text.split()),
        }

    proposal = Proposal(
        user_id=current_user.id,
        title=proposal_data.title,
        raw_text=proposal_data.raw_text,
        source_filename=None,
        structured_data=structured,
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


@router.post(
    "/upload",
    response_model=ProposalDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_proposal(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if title is not None and not title.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Proposal title cannot be blank",
        )

    file_bytes = await file.read()
    try:
        parsed = parse_uploaded_document(file.filename, file_bytes)
    except DocumentValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    final_title = (
        title.strip()[:255]
        if title and title.strip()
        else (Path(parsed.filename).stem[:255] or "Untitled Proposal")
    )

    proposal = Proposal(
        user_id=current_user.id,
        title=final_title,
        raw_text=parsed.text,
        source_filename=parsed.filename,
        structured_data={
            "source_type": "upload",
            "extension": parsed.extension,
            "size_bytes": parsed.size_bytes,
            "char_count": parsed.char_count,
            "word_count": parsed.word_count,
        },
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


@router.get("", response_model=list[ProposalSummaryResponse])
def list_proposals(
    user_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Proposal)

    if current_user.role == "admin":
        if user_id:
            query = query.filter(Proposal.user_id == user_id)
    else:
        query = query.filter(Proposal.user_id == current_user.id)

    return query.order_by(Proposal.created_at.desc()).all()


@router.get("/{proposal_id}", response_model=ProposalDetailResponse)
def get_proposal(
    proposal_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_authorized_proposal(proposal_id, current_user, db)


@router.get("/{proposal_id}/matches", response_model=ProposalMatchesResponse)
def match_proposal_policies(
    proposal_id: str,
    top_k: int = Query(default=5, ge=1, le=50),
    min_score: float = Query(default=0.01, ge=0.0, le=1.0),
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proposal = get_authorized_proposal(proposal_id, current_user, db)

    query_text = "\n".join(
        part for part in (proposal.title, proposal.raw_text or "") if part
    )
    retrieval = retrieve_relevant_chunks(
        db=db,
        query_text=query_text,
        top_k=top_k,
        min_score=min_score,
        category=category,
    )

    return ProposalMatchesResponse(
        proposal_id=proposal.id,
        proposal_title=proposal.title,
        total_active_chunks_searched=retrieval.total_active_chunks,
        matches=[
            PolicyChunkMatchResponse(
                policy_id=m.policy_id,
                policy_name=m.policy_name,
                policy_category=m.policy_category,
                policy_version=m.policy_version,
                chunk_id=m.chunk_id,
                chunk_index=m.chunk_index,
                section_ref=m.section_ref,
                content=m.content,
                score=m.score,
                matched_terms=m.matched_terms,
            )
            for m in retrieval.matches
        ],
    )
