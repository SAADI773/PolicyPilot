from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Evaluation, PolicyChunk, Proposal, User, Violation
from app.schemas import (
    ClauseRewriteRequest,
    ClauseRewriteResponse,
    PolicyChunkMatchResponse,
    ProposalClauseResponse,
    ProposalCreate,
    ProposalDetailResponse,
    ProposalDraftRequest,
    ProposalDraftResponse,
    ProposalMatchesResponse,
    ProposalSummaryResponse,
)
from app.services.ai_assist import draft_proposal_from_prompt, rewrite_clause_with_ai
from app.services.compliance_helpers import split_proposal_into_clauses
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


def _build_proposal_detail(proposal: Proposal) -> ProposalDetailResponse:
    clauses = [
        ProposalClauseResponse(id=c["id"], section=c["section"], text=c["text"], status="compliant", violationId=None)
        for c in split_proposal_into_clauses(proposal.raw_text)
    ]
    return ProposalDetailResponse(
        id=proposal.id,
        user_id=proposal.user_id,
        title=proposal.title,
        counterparty=proposal.counterparty,
        author=proposal.author,
        regulations=proposal.regulations,
        source_filename=proposal.source_filename,
        structured_data=proposal.structured_data,
        created_at=proposal.created_at,
        raw_text=proposal.raw_text,
        clauses=clauses,
    )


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
        counterparty=proposal_data.counterparty,
        author=proposal_data.author or "Worker Agent",
        regulations=proposal_data.regulations,
        raw_text=proposal_data.raw_text,
        source_filename=None,
        structured_data=structured,
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return _build_proposal_detail(proposal)


@router.post("/draft", response_model=ProposalDraftResponse, status_code=status.HTTP_201_CREATED)
def draft_proposal(
    payload: ProposalDraftRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = draft_proposal_from_prompt(payload.prompt)
    proposal_id: str | None = None
    if payload.save:
        proposal = Proposal(
            user_id=current_user.id,
            title=draft["title"],
            counterparty=draft["counterparty"],
            author="Worker Agent",
            raw_text=draft["raw_text"],
            source_filename=None,
            structured_data={
                "source_type": "ai_draft",
                "prompt": payload.prompt,
                "model_name": draft["model_name"],
                "char_count": len(draft["raw_text"]),
                "word_count": len(draft["raw_text"].split()),
            },
        )
        db.add(proposal)
        db.commit()
        db.refresh(proposal)
        proposal_id = proposal.id

    clauses = [
        ProposalClauseResponse(id=c["id"], section=c["section"], text=c["text"], status="compliant", violationId=None)
        for c in split_proposal_into_clauses(draft["raw_text"])
    ]
    return ProposalDraftResponse(
        title=draft["title"],
        counterparty=draft["counterparty"],
        raw_text=draft["raw_text"],
        model_name=draft["model_name"],
        proposal_id=proposal_id,
        clauses=clauses,
    )


@router.post("/rewrite", response_model=ClauseRewriteResponse)
def rewrite_clause(
    payload: ClauseRewriteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule_citation = payload.rule_citation
    rationale = payload.rationale
    template = payload.suggested_template

    if payload.violation_id:
        row = (
            db.query(Violation, Proposal)
            .join(Evaluation, Violation.evaluation_id == Evaluation.id)
            .join(Proposal, Evaluation.proposal_id == Proposal.id)
            .filter(Violation.id == payload.violation_id)
            .first()
        )
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Violation not found",
            )
        viol, proposal = row
        if proposal.user_id != current_user.id and current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this violation",
            )
        chunk = db.query(PolicyChunk).filter(PolicyChunk.id == viol.policy_chunk_id).first()
        rule_citation = rule_citation or (chunk.section_ref if chunk else None)
        rationale = rationale or viol.description
        template = template or viol.suggested_fix or (chunk.compliant_template if chunk else None)

    rewritten = rewrite_clause_with_ai(
        clause_text=payload.clause_text,
        rule_citation=rule_citation,
        rationale=rationale,
        suggested_template=template,
    )

    current_user.monthly_rewrite_credits_used = int(current_user.monthly_rewrite_credits_used or 0) + 1
    db.commit()
    db.refresh(current_user)

    return ClauseRewriteResponse(
        original_text=rewritten["original_text"],
        rewritten_text=rewritten["rewritten_text"],
        explanation=rewritten["explanation"],
        model_name=rewritten["model_name"],
        credits_used=int(current_user.monthly_rewrite_credits_used or 0),
    )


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
        counterparty="Uploaded Document",
        author=current_user.full_name or current_user.email,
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
    return _build_proposal_detail(proposal)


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
    proposal = get_authorized_proposal(proposal_id, current_user, db)
    return _build_proposal_detail(proposal)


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
