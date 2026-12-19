import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import (
    StudioAgent,
    StudioAuditEntry,
    StudioDocument,
    StudioRule,
    User,
)
from app.schemas import (
    PendingAiRuleProposalResponse,
    StudioAgentBuildResponse,
    StudioAgentFromDocRequest,
    StudioAgentResponse,
    StudioAuditLogResponse,
    StudioClauseEvaluationResponse,
    StudioDocumentCreateRequest,
    StudioDocumentResponse,
    StudioEvaluateRequest,
    StudioEvaluateResponse,
    StudioRuleCreateRequest,
    StudioRuleResponse,
    StudioRuleSynthesizeRequest,
    StudioRuleUpdateRequest,
)
from app.services.ai_assist import extract_rules_from_policy_doc, synthesize_studio_rule

router = APIRouter(prefix="/studio", tags=["3-Step Studio"])


def _log_studio(db: Session, user_id: str, actor: str, text: str) -> None:
    db.add(StudioAuditEntry(user_id=user_id, actor=actor, text=text))


def _to_agent_resp(agent: StudioAgent) -> StudioAgentResponse:
    return StudioAgentResponse(
        id=agent.id,
        name=agent.name,
        sourceDocName=agent.source_doc_name,
        description=agent.description,
        createdAt=agent.created_at.strftime("%H:%M") if agent.created_at else "Built-in",
        isBuiltIn=(agent.user_id is None),
    )


def _to_rule_resp(rule: StudioRule) -> StudioRuleResponse:
    sev = "warning" if rule.severity == "warning" else "violation"
    return StudioRuleResponse(
        id=rule.id,
        title=rule.title,
        citation=rule.citation,
        severity=sev,  # type: ignore[arg-type]
        enabled=bool(rule.enabled),
        triggers=list(rule.triggers or []),
        suggestedFix=rule.suggested_fix,
        rationale=rule.rationale,
        agentId=rule.agent_id,
        agentName=rule.agent_name,
    )


def _to_doc_resp(doc: StudioDocument) -> StudioDocumentResponse:
    return StudioDocumentResponse(
        id=doc.id,
        name=doc.name,
        tag=doc.tag,
        content=doc.content,
    )


def _build_rewrite(original_clause: str, fix_text: str) -> str:
    match = re.match(r"^(\d+\.\s*[^:]+:\s*)", original_clause)
    prefix = match.group(1) if match else ""
    return prefix + fix_text


@router.get("/agents", response_model=list[StudioAgentResponse])
def list_studio_agents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(StudioAgent)
        .filter((StudioAgent.user_id == current_user.id) | (StudioAgent.user_id.is_(None)))
        .order_by(StudioAgent.created_at.desc())
        .all()
    )
    return [_to_agent_resp(a) for a in rows]


@router.post(
    "/agents/from-document",
    response_model=StudioAgentBuildResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_agent_from_document(
    payload: StudioAgentFromDocRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    extracted = extract_rules_from_policy_doc(
        agent_name=payload.name.strip(),
        doc_name=payload.source_doc_name.strip(),
        raw_policy_text=payload.raw_text,
    )
    agent = StudioAgent(
        user_id=current_user.id,
        name=payload.name.strip(),
        source_doc_name=payload.source_doc_name.strip(),
        description=f"{len(extracted)} rule(s) built from {payload.source_doc_name.strip()}.",
    )
    db.add(agent)
    db.flush()

    db_rules = [
        StudioRule(
            user_id=current_user.id,
            agent_id=agent.id,
            agent_name=agent.name,
            title=r["title"],
            citation=r["citation"],
            severity=r["severity"],
            enabled=True,
            triggers=r["triggers"],
            suggested_fix=r["suggested_fix"],
            rationale=r["rationale"],
        )
        for r in extracted
    ]
    if db_rules:
        db.add_all(db_rules)
    _log_studio(
        db,
        current_user.id,
        "Agent Builder",
        f'Created "{agent.name}" with {len(db_rules)} rule(s) from {agent.source_doc_name}.',
    )
    db.commit()
    db.refresh(agent)
    for r in db_rules:
        db.refresh(r)

    return StudioAgentBuildResponse(
        agent=_to_agent_resp(agent),
        rules=[_to_rule_resp(r) for r in db_rules],
    )


@router.delete("/agents/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_studio_agent(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agent = db.query(StudioAgent).filter(StudioAgent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Studio agent not found")
    if agent.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted to delete this agent")
    db.query(StudioRule).filter(StudioRule.agent_id == agent.id).delete()
    _log_studio(db, current_user.id, "PolicyPilot", f'Deleted agent "{agent.name}".')
    db.delete(agent)
    db.commit()
    return None


@router.get("/rules", response_model=list[StudioRuleResponse])
def list_studio_rules(
    agent_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(StudioRule).filter(
        (StudioRule.user_id == current_user.id) | (StudioRule.user_id.is_(None))
    )
    if agent_id and agent_id != "all":
        query = query.filter(StudioRule.agent_id == agent_id)
    rows = query.order_by(StudioRule.created_at.desc()).all()
    return [_to_rule_resp(r) for r in rows]


@router.post("/rules", response_model=StudioRuleResponse, status_code=status.HTTP_201_CREATED)
def create_studio_rule(
    payload: StudioRuleCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = StudioRule(
        user_id=current_user.id,
        agent_id=payload.agentId,
        agent_name=payload.agentName,
        title=payload.title.strip(),
        citation=payload.citation.strip(),
        severity=payload.severity,
        enabled=payload.enabled,
        triggers=[t.strip().lower() for t in payload.triggers if t.strip()],
        suggested_fix=payload.suggestedFix.strip(),
        rationale=payload.rationale.strip(),
    )
    db.add(rule)
    _log_studio(db, current_user.id, "Reviewer", f'Added rule "{rule.title}" ({rule.citation}).')
    db.commit()
    db.refresh(rule)
    return _to_rule_resp(rule)


@router.patch("/rules/{rule_id}", response_model=StudioRuleResponse)
def update_studio_rule(
    rule_id: str,
    payload: StudioRuleUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(StudioRule).filter(StudioRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Studio rule not found")
    if rule.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted to update this rule")

    if payload.title is not None:
        rule.title = payload.title.strip()
    if payload.citation is not None:
        rule.citation = payload.citation.strip()
    if payload.severity is not None:
        rule.severity = payload.severity
    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.triggers is not None:
        rule.triggers = [t.strip().lower() for t in payload.triggers if t.strip()]
    if payload.suggestedFix is not None:
        rule.suggested_fix = payload.suggestedFix.strip()
    if payload.rationale is not None:
        rule.rationale = payload.rationale.strip()

    db.commit()
    db.refresh(rule)
    return _to_rule_resp(rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_studio_rule(
    rule_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(StudioRule).filter(StudioRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Studio rule not found")
    if rule.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted to delete this rule")
    _log_studio(db, current_user.id, "Reviewer", f'Removed rule "{rule.title}".')
    db.delete(rule)
    db.commit()
    return None


@router.post("/rules/synthesize", response_model=PendingAiRuleProposalResponse)
def synthesize_rule(
    payload: StudioRuleSynthesizeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    synthesized = synthesize_studio_rule(payload.prompt)
    _log_studio(db, current_user.id, "AI Synthesizer", f'Drafted rule proposal "{synthesized["title"]}".')
    db.commit()
    return PendingAiRuleProposalResponse(**synthesized)


@router.get("/documents", response_model=list[StudioDocumentResponse])
def list_studio_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(StudioDocument)
        .filter((StudioDocument.user_id == current_user.id) | (StudioDocument.user_id.is_(None)))
        .order_by(StudioDocument.created_at.desc())
        .all()
    )
    return [_to_doc_resp(d) for d in rows]


@router.post("/documents", response_model=StudioDocumentResponse, status_code=status.HTTP_201_CREATED)
def create_studio_document(
    payload: StudioDocumentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = StudioDocument(
        user_id=current_user.id,
        name=payload.name.strip(),
        tag=payload.tag.strip(),
        content=payload.content.strip(),
    )
    db.add(doc)
    _log_studio(db, current_user.id, "Reviewer", f'Uploaded Studio document "{doc.name}".')
    db.commit()
    db.refresh(doc)
    return _to_doc_resp(doc)


@router.post("/evaluate", response_model=StudioEvaluateResponse)
def evaluate_studio_document(
    payload: StudioEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc_name = payload.name or "Studio Document"
    content = payload.content or ""
    if payload.document_id:
        doc = db.query(StudioDocument).filter(StudioDocument.id == payload.document_id).first()
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Studio document not found")
        if doc.user_id is not None and doc.user_id != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted to access this document")
        doc_name = doc.name
        content = doc.content

    if not content.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide document_id or non-empty content",
        )

    rule_query = db.query(StudioRule).filter(
        StudioRule.enabled.is_(True),
        (StudioRule.user_id == current_user.id) | (StudioRule.user_id.is_(None)),
    )
    if payload.agent_id and payload.agent_id != "all":
        rule_query = rule_query.filter(StudioRule.agent_id == payload.agent_id)
    active_rules = rule_query.all()

    blocks = [b.strip() for b in re.split(r"\n\s*\n+", content.strip()) if b.strip()]
    penalty = 0
    evaluations: list[StudioClauseEvaluationResponse] = []
    viol_count = 0
    warn_count = 0

    for idx, clause_text in enumerate(blocks):
        lower = clause_text.lower()
        matches = [
            _to_rule_resp(r)
            for r in active_rules
            if any(str(t).strip() and str(t).strip().lower() in lower for t in (r.triggers or []))
        ]
        if any(m.severity == "violation" for m in matches):
            st = "violation"
            penalty += 16
            viol_count += 1
        elif matches:
            st = "warning"
            penalty += 7
            warn_count += 1
        else:
            st = "compliant"

        primary = matches[0] if matches else None
        suggested = _build_rewrite(clause_text, primary.suggestedFix) if primary else clause_text
        evaluations.append(
            StudioClauseEvaluationResponse(
                index=idx,
                label=f"Clause {idx + 1}",
                text=clause_text,
                status=st,  # type: ignore[arg-type]
                matches=matches,
                primaryRule=primary,
                suggestedRewrite=suggested,
            )
        )

    score = 100 if not blocks else max(15, min(100, round(100 - penalty)))
    _log_studio(
        db,
        current_user.id,
        "Audit Agent",
        f'Evaluated "{doc_name}" — Score {score} ({viol_count} violation(s), {warn_count} warning(s)).',
    )
    db.commit()

    return StudioEvaluateResponse(
        document_name=doc_name,
        score=score,
        evaluations=evaluations,
        violation_count=viol_count,
        warning_count=warn_count,
    )


@router.get("/logs", response_model=list[StudioAuditLogResponse])
def list_studio_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(StudioAuditEntry)
        .filter(StudioAuditEntry.user_id == current_user.id)
        .order_by(StudioAuditEntry.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        StudioAuditLogResponse(
            time=row.created_at.strftime("%H:%M:%S") if row.created_at else "",
            actor=row.actor,
            text=row.text,
        )
        for row in rows
    ]
