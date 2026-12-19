
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator


class UserCreate(BaseModel):
    email: str
    password: str = Field(min_length=8)


class UserResponse(BaseModel):
    id: str
    email: str
    role: str

    model_config = {"from_attributes": True}


class UserLogin(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


def _strip_non_empty(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} cannot be blank")
    return stripped


class PolicyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    category: str | None = Field(default=None, max_length=100)
    version: str = Field(default="1.0", min_length=1, max_length=20)
    effective_date: date | None = None
    is_active: bool = True
    content: str = Field(min_length=1)
    chunk_size: int = Field(default=800, ge=100, le=4000)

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
    category: str | None = Field(default=None, max_length=100)
    version: str | None = Field(default=None, min_length=1, max_length=20)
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
    content: str
    chunk_index: int

    model_config = {"from_attributes": True}


class PolicySummaryResponse(BaseModel):
    id: str
    name: str
    category: str | None
    version: str
    effective_date: date | None
    is_active: bool
    created_at: datetime
    chunk_count: int


class PolicyDetailResponse(PolicySummaryResponse):
    chunks: list[PolicyChunkResponse]
    archived_previous_policy_id: str | None = None


class ProposalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    raw_text: str = Field(min_length=1)
    structured_data: dict | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _strip_non_empty(v, "Proposal title")

    @field_validator("raw_text")
    @classmethod
    def validate_raw_text(cls, v: str) -> str:
        return _strip_non_empty(v, "Proposal text")


class ProposalSummaryResponse(BaseModel):
    id: str
    user_id: str
    title: str
    source_filename: str | None
    structured_data: dict | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ProposalDetailResponse(ProposalSummaryResponse):
    raw_text: str | None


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


class EvaluationRequest(BaseModel):
    top_k: int = Field(default=5, ge=1, le=50)
    category: str | None = Field(default=None, max_length=100)

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        return stripped or None


class ViolationResponse(BaseModel):
    id: str
    policy_chunk_id: str
    policy_id: str | None = None
    policy_name: str | None = None
    section_ref: str | None = None
    severity: str
    description: str
    recommendation: str | None


class ReasoningStepResponse(BaseModel):
    id: str
    step_order: int
    step_type: str
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


class EvaluationSummaryResponse(BaseModel):
    id: str
    proposal_id: str
    proposal_title: str | None = None
    status: str
    result: str | None
    summary: str | None
    model_name: str | None
    duration_ms: int | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None
    violation_count: int = 0


class EvaluationDetailResponse(EvaluationSummaryResponse):
    violations: list[ViolationResponse]
    reasoning_steps: list[ReasoningStepResponse]
