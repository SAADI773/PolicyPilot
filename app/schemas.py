from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Auth & Account
# ---------------------------------------------------------------------------


class UserCreate(BaseModel):
    email: str
    password: str = Field(min_length=8)
    full_name: str | None = Field(default=None, max_length=255)
    organization: str | None = Field(default=None, max_length=255)


class UserResponse(BaseModel):
    id: str
    email: str
    role: str
    full_name: str | None = None
    organization: str | None = None
    plan: str = "Team Pro"

    model_config = {"from_attributes": True}


class UserLogin(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class AccountProfileResponse(BaseModel):
    id: str
    fullName: str
    email: str
    role: str
    organization: str
    plan: str


class AccountProfileUpdate(BaseModel):
    fullName: str | None = Field(default=None, max_length=255)
    organization: str | None = Field(default=None, max_length=255)
    plan: str | None = Field(default=None, max_length=50)
    # Also accept snake_case aliases
    full_name: str | None = Field(default=None, max_length=255)


class UsageMetricResponse(BaseModel):
    id: str
    label: str
    used: int
    limit: int
    unit: str


class UsageSummaryResponse(BaseModel):
    plan: str
    status: str = "In Good Standing"
    metrics: list[UsageMetricResponse]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _strip_non_empty(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} cannot be blank")
    return stripped


# ---------------------------------------------------------------------------
# Policies & Knowledge Base Rules
# ---------------------------------------------------------------------------


class PolicyPassageInput(BaseModel):
    article: str | None = Field(default=None, max_length=100)
    title: str | None = Field(default=None, max_length=255)
    text: str = Field(min_length=1)
    keywords: list[str] = Field(default_factory=list)
    compliant_template: str | None = None
    rationale: str | None = None


class PolicyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    code: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    version: str = Field(default="1.0", min_length=1, max_length=20)
    tags: list[str] | None = None
    effective_date: date | None = None
    is_active: bool = True
    content: str = Field(min_length=1)
    chunk_size: int = Field(default=800, ge=100, le=4000)
    keywords: list[str] | None = None
    compliant_template: str | None = None
    rationale: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _strip_non_empty(v, "Policy name")

    @field_validator("version")
    @classmethod
    def validate_version(cls, v: str) -> str:
        return _strip_non_empty(v, "Policy version")

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: str) -> str:
        return _strip_non_empty(v, "Policy content")

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        return stripped or None


class PolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    code: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    version: str | None = Field(default=None, min_length=1, max_length=20)
    tags: list[str] | None = None
    effective_date: date | None = None
    is_active: bool | None = None
    content: str | None = Field(default=None, min_length=1)
    chunk_size: int = Field(default=800, ge=100, le=4000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        return _strip_non_empty(v, "Policy name") if v is not None else None

    @field_validator("version")
    @classmethod
    def validate_version(cls, v: str | None) -> str | None:
        return _strip_non_empty(v, "Policy version") if v is not None else None

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: str | None) -> str | None:
        return _strip_non_empty(v, "Policy content") if v is not None else None

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        return stripped or None


class PolicyChunkResponse(BaseModel):
    id: str
    policy_id: str
    section_ref: str | None
    title: str | None = None
    content: str
    keywords: list[str] | None = None
    compliant_template: str | None = None
    rationale: str | None = None
    severity: str | None = None
    chunk_index: int

    model_config = {"from_attributes": True}


class PolicySummaryResponse(BaseModel):
    id: str
    code: str | None = None
    name: str
    category: str | None
    version: str
    tags: list[str] | None = None
    effective_date: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None
    chunk_count: int


class PolicyDetailResponse(PolicySummaryResponse):
    chunks: list[PolicyChunkResponse]
    archived_previous_policy_id: str | None = None


class SemanticSearchResultResponse(BaseModel):
    id: str
    policy_id: str
    regCode: str
    regTitle: str
    article: str
    title: str
    text: str
    keywords: list[str] = Field(default_factory=list)
    compliantTemplate: str | None = None
    rationale: str | None = None
    similarity: float
    matched_terms: list[str] = Field(default_factory=list)


class RegulationRuleCreateRequest(BaseModel):
    code: str | None = Field(default=None, max_length=100)
    title: str = Field(min_length=1, max_length=255)
    category: str = Field(default="Internal Corporate Policy", max_length=100)
    rule_text: str = Field(min_length=1)
    keywords: list[str] = Field(default_factory=list)
    compliant_template: str | None = None
    rationale: str | None = None
    tags: list[str] = Field(default_factory=lambda: ["Custom", "Rule"])
    status: Literal["Active", "Paused"] = "Active"


class RegulationRuleUpdateRequest(BaseModel):
    code: str | None = Field(default=None, max_length=100)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    category: str | None = Field(default=None, max_length=100)
    tags: list[str] | None = None
    status: Literal["Active", "Paused"] | None = None
    is_active: bool | None = None


class RegulationPassageResponse(BaseModel):
    id: str
    article: str
    title: str
    text: str
    keywords: list[str] = Field(default_factory=list)
    compliantTemplate: str | None = None
    rationale: str | None = None


class RegulationItemResponse(BaseModel):
    id: str
    code: str
    title: str
    category: str
    chunks: int
    lastUpdated: str
    status: Literal["Active", "Paused"]
    tags: list[str] = Field(default_factory=list)
    passages: list[RegulationPassageResponse] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Proposals & Clauses
# ---------------------------------------------------------------------------


class ProposalClauseResponse(BaseModel):
    id: str
    section: str
    text: str
    originalText: str | None = None
    fixedText: str | None = None
    status: Literal["compliant", "violation", "warning"] = "compliant"
    violationId: str | None = None
    violationIds: list[str] = Field(default_factory=list)
    suggestedFixes: list[str] = Field(default_factory=list)


class ProposalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    raw_text: str = Field(min_length=1)
    counterparty: str | None = Field(default=None, max_length=255)
    author: str | None = Field(default=None, max_length=100)
    regulations: list[str] | None = None
    structured_data: dict | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _strip_non_empty(v, "Proposal title")

    @field_validator("raw_text")
    @classmethod
    def validate_raw_text(cls, v: str) -> str:
        return _strip_non_empty(v, "Proposal text")


class ProposalDraftRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=4000)
    save: bool = True


class ProposalDraftResponse(BaseModel):
    title: str
    counterparty: str
    raw_text: str
    model_name: str
    proposal_id: str | None = None
    clauses: list[ProposalClauseResponse] = Field(default_factory=list)


class ClauseRewriteRequest(BaseModel):
    clause_text: str = Field(min_length=1, max_length=10000)
    rule_citation: str | None = Field(default=None, max_length=255)
    rationale: str | None = Field(default=None, max_length=2000)
    suggested_template: str | None = Field(default=None, max_length=10000)
    violation_id: str | None = None


class ClauseRewriteResponse(BaseModel):
    original_text: str
    rewritten_text: str
    explanation: str
    model_name: str
    credits_used: int = 0


class ProposalSummaryResponse(BaseModel):
    id: str
    user_id: str
    title: str
    counterparty: str | None = None
    author: str | None = None
    regulations: list[str] | None = None
    source_filename: str | None
    structured_data: dict | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ProposalDetailResponse(ProposalSummaryResponse):
    raw_text: str | None
    clauses: list[ProposalClauseResponse] = Field(default_factory=list)


class PolicyChunkMatchResponse(BaseModel):
    policy_id: str
    policy_name: str
    policy_category: str | None
    policy_version: str
    chunk_id: str
    chunk_index: int
    section_ref: str | None
    content: str
    score: float
    matched_terms: list[str]


class ProposalMatchesResponse(BaseModel):
    proposal_id: str
    proposal_title: str
    total_active_chunks_searched: int
    matches: list[PolicyChunkMatchResponse]


# ---------------------------------------------------------------------------
# Evaluations, Violations & Reasoning Steps
# ---------------------------------------------------------------------------


def _normalize_eval_category(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped or stripped.lower() == "string":
        return None
    return stripped


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"top_k": 5, "category": None}}
    )

    top_k: int = Field(default=5, ge=1, le=50)
    category: str | None = Field(default=None, max_length=100, examples=[None])

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str | None) -> str | None:
        return _normalize_eval_category(v)


class InlineEvaluateProposalRequest(BaseModel):
    """Supports both existing proposal_id OR inline document submission from the frontend."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "Server purchase",
                "raw_text": "Proposal text to evaluate...",
                "top_k": 5,
                "category": None,
            }
        }
    )

    proposal_id: str | None = None
    title: str | None = Field(default=None, max_length=255)
    counterparty: str | None = Field(default=None, max_length=255)
    raw_text: str | None = None
    top_k: int = Field(default=5, ge=1, le=50)
    category: str | None = Field(default=None, max_length=100, examples=[None])

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str | None) -> str | None:
        return _normalize_eval_category(v)


class ViolationDecisionUpdate(BaseModel):
    status: Literal["open", "accepted", "edited", "rejected", "reopen"]
    edited_text: str | None = None
    decision_note: str | None = None


class ReevaluateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    top_k: int = Field(default=5, ge=1, le=50)
    category: str | None = Field(default=None, max_length=100, examples=[None])
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str | None) -> str | None:
        return _normalize_eval_category(v)


class ViolationDecisionLogResponse(BaseModel):
    id: str
    evaluation_id: str
    violation_id: str
    action: str
    previous_status: str | None = None
    new_status: str
    edited_text: str | None = None
    decision_note: str | None = None
    reviewer_id: str
    reviewer_email: str
    reviewer_name: str | None = None
    score_after: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ViolationResponse(BaseModel):
    id: str
    policy_chunk_id: str
    policy_id: str | None = None
    policy_name: str | None = None
    section_ref: str | None = None
    severity: str
    ui_severity: Literal["violation", "warning"] = "violation"
    clause_id: str | None = None
    section: str | None = None
    title: str | None = None
    original_text: str | None = None
    suggested_fix: str | None = None
    source_snippet: str | None = None
    confidence: float = 95.0
    score_impact: int = 10
    status: Literal["open", "accepted", "edited", "rejected"] = "open"
    edited_text: str | None = None
    decision_note: str | None = None
    reviewed_by: str | None = None
    reviewed_by_email: str | None = None
    reviewed_at: datetime | None = None
    description: str
    recommendation: str | None


class ReasoningStepResponse(BaseModel):
    id: str
    step_order: int
    step_type: str
    content: str
    clause_id: str | None = None
    violation_id: str | None = None
    section: str | None = None
    retrieved_doc: str | None = None
    verdict: str | None = None
    confidence: float | None = None
    latency_ms: int | None = None
    rag_passage: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentMessageResponse(BaseModel):
    id: str
    agent: Literal["worker", "policy", "user"]
    name: str
    role: str
    timestamp: str
    content: str
    citation: str | None = None
    violationId: str | None = None
    whySummary: str | None = None


class EvaluationSummaryResponse(BaseModel):
    id: str
    proposal_id: str
    proposal_title: str | None = None
    parent_evaluation_id: str | None = None
    status: str
    result: str | None
    original_result: str | None = None
    compliance_score: int | None = None
    original_score: int | None = None
    review_complete: bool = False
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None
    verification_hash: str | None = None
    summary: str | None
    model_name: str | None
    duration_ms: int | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None
    violation_count: int = 0


class EvaluationDetailResponse(EvaluationSummaryResponse):
    clauses: list[ProposalClauseResponse] = Field(default_factory=list)
    agent_messages: list[AgentMessageResponse] = Field(default_factory=list)
    violations: list[ViolationResponse]
    reasoning_steps: list[ReasoningStepResponse]
    decision_history: list[ViolationDecisionLogResponse] = Field(default_factory=list)


class ViolationDecisionResponse(BaseModel):
    violation: ViolationResponse
    evaluation_id: str
    compliance_score: int | None = None
    original_score: int | None = None
    result: str | None = None
    original_result: str | None = None
    review_complete: bool = False
    reviewed_at: datetime | None = None
    decision_log_id: str | None = None


class AuditLogRowResponse(BaseModel):
    id: str
    evaluation_id: str
    proposal_id: str
    title: str
    category: str
    frameworks: list[str]
    score: int | None = None
    status: str
    updated: str
    reviewer: str
    hash: str
    violation_count: int = 0
    created_at: datetime


class ComplianceReportResponse(BaseModel):
    platform: str = "PolicyPilot Compliance Proof v2.4"
    evaluationId: str
    proposalId: str
    title: str
    complianceScore: int | None = None
    result: str | None = None
    verificationHash: str
    timestamp: str
    clausesAudited: int
    clauses: list[ProposalClauseResponse]
    violationsSummary: list[ViolationResponse]
    finalDocument: str


# ---------------------------------------------------------------------------
# Dashboard Analytics
# ---------------------------------------------------------------------------


class TrendPointResponse(BaseModel):
    label: str
    score: float
    count: int


class ViolationBreakdownItem(BaseModel):
    label: str
    count: int
    pct: float
    color: str


class DashboardSummaryResponse(BaseModel):
    proposals_reviewed: int
    compliance_rate: float
    violations_caught: int
    avg_review_time_seconds: float
    active_rules_count: int
    trend_data: list[TrendPointResponse]
    violation_breakdown: list[ViolationBreakdownItem]
    recent_proposals: list[AuditLogRowResponse]


# ---------------------------------------------------------------------------
# 3-Step Studio
# ---------------------------------------------------------------------------


class StudioAgentResponse(BaseModel):
    id: str
    name: str
    sourceDocName: str
    description: str
    createdAt: str
    isBuiltIn: bool = False


class StudioAgentFromDocRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    source_doc_name: str = Field(default="Uploaded_Policy.txt", max_length=255)
    raw_text: str = Field(min_length=10)


class StudioRuleResponse(BaseModel):
    id: str
    title: str
    citation: str
    severity: Literal["violation", "warning"]
    enabled: bool
    triggers: list[str]
    suggestedFix: str
    rationale: str
    agentId: str | None = None
    agentName: str | None = None


class StudioRuleCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    citation: str = Field(default="INTERNAL-POL", min_length=1, max_length=120)
    severity: Literal["violation", "warning"] = "violation"
    enabled: bool = True
    triggers: list[str] = Field(min_length=1)
    suggestedFix: str = Field(min_length=1)
    rationale: str = Field(default="Added in Compliance Studio.")
    agentId: str | None = None
    agentName: str | None = None


class StudioRuleUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    citation: str | None = Field(default=None, min_length=1, max_length=120)
    severity: Literal["violation", "warning"] | None = None
    enabled: bool | None = None
    triggers: list[str] | None = None
    suggestedFix: str | None = None
    rationale: str | None = None


class StudioRuleSynthesizeRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=4000)


class PendingAiRuleProposalResponse(BaseModel):
    engineLabel: str
    title: str
    citation: str
    severity: Literal["violation", "warning"]
    triggers: list[str]
    suggestedFix: str
    rationale: str
    command: str
    model_name: str


class StudioAgentBuildResponse(BaseModel):
    agent: StudioAgentResponse
    rules: list[StudioRuleResponse]


class StudioDocumentCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    tag: str = Field(default="Custom Document", max_length=120)
    content: str = Field(min_length=1)


class StudioDocumentResponse(BaseModel):
    id: str
    name: str
    tag: str
    content: str


class StudioEvaluateRequest(BaseModel):
    document_id: str | None = None
    name: str | None = None
    content: str | None = None
    agent_id: str | None = None


class StudioClauseEvaluationResponse(BaseModel):
    index: int
    label: str
    text: str
    status: Literal["compliant", "violation", "warning"]
    matches: list[StudioRuleResponse]
    primaryRule: StudioRuleResponse | None = None
    suggestedRewrite: str


class StudioEvaluateResponse(BaseModel):
    document_name: str
    score: int
    evaluations: list[StudioClauseEvaluationResponse]
    violation_count: int
    warning_count: int


class StudioAuditLogResponse(BaseModel):
    time: str
    actor: str
    text: str
