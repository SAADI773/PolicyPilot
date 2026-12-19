import {
  AgentMessage,
  ComplianceReportData,
  DashboardSummaryData,
  DecisionHistoryItem,
  EvaluationMeta,
  EvaluationResultType,
  PastProposalRow,
  PendingAiRuleProposal,
  ProposalClause,
  ProposalDocument,
  ReasoningStep,
  RegulationItem,
  SemanticSearchResult,
  StudioAuditLog,
  StudioClauseEvaluation,
  StudioDocument,
  StudioPolicyAgent,
  StudioRule,
  UsageSummaryData,
  ViolationItem,
  ViolationStatus,
} from '../types/compliance';
import { AccountProfile, getBackendEndpoints } from './backendConfig';
import { clearSession, getAuthHeaders } from './authService';

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, message: string, body?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
  }
}

type UnauthorizedHandler = () => void;
let onUnauthorized: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  onUnauthorized = handler;
}

function parseErrorMessage(body: unknown, status: number): string {
  if (body && typeof body === 'object') {
    const rec = body as {
      detail?: string | Array<{ msg?: string }>;
      error_message?: string;
      summary?: string;
    };
    if (typeof rec.detail === 'string' && rec.detail.trim()) return rec.detail;
    if (Array.isArray(rec.detail) && rec.detail[0]?.msg) return rec.detail[0].msg;
    if (typeof rec.error_message === 'string' && rec.error_message.trim()) {
      return rec.error_message;
    }
    if (typeof rec.summary === 'string' && rec.summary.trim()) return rec.summary;
  }
  return `Request failed (HTTP ${status}).`;
}

async function apiFetch<T>(
  url: string,
  options: RequestInit = {},
  config: { allowStatuses?: number[]; skipAuth?: boolean } = {}
): Promise<{ status: number; data: T }> {
  const headers: Record<string, string> = {
    ...(config.skipAuth ? {} : getAuthHeaders()),
    ...((options.headers as Record<string, string> | undefined) ?? {}),
  };

  if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  let res: Response;
  try {
    res = await fetch(url, { ...options, headers });
  } catch {
    throw new ApiError(0, 'Unable to reach backend server. Ensure FastAPI is running.');
  }

  if (res.status === 204) {
    return { status: 204, data: undefined as T };
  }

  let body: unknown = null;
  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      body = await res.json();
    } catch {
      body = null;
    }
  } else {
    try {
      body = await res.text();
    } catch {
      body = null;
    }
  }

  if (res.status === 401 && !config.skipAuth) {
    clearSession();
    onUnauthorized?.();
    throw new ApiError(401, parseErrorMessage(body, 401), body);
  }

  if (!res.ok && !config.allowStatuses?.includes(res.status)) {
    throw new ApiError(res.status, parseErrorMessage(body, res.status), body);
  }

  return { status: res.status, data: body as T };
}

// ---------------------------------------------------------------------------
// Backend Response Shapes & Mappers
// ---------------------------------------------------------------------------

export interface BackendViolationResponse {
  id: string;
  policy_chunk_id: string;
  policy_id?: string | null;
  policy_name?: string | null;
  section_ref?: string | null;
  severity: string;
  ui_severity: 'violation' | 'warning';
  clause_id?: string | null;
  section?: string | null;
  title?: string | null;
  original_text?: string | null;
  suggested_fix?: string | null;
  source_snippet?: string | null;
  confidence: number;
  score_impact: number;
  status: ViolationStatus;
  edited_text?: string | null;
  decision_note?: string | null;
  reviewed_by?: string | null;
  reviewed_by_email?: string | null;
  reviewed_at?: string | null;
  description: string;
  recommendation?: string | null;
}

export interface BackendReasoningStepResponse {
  id: string;
  step_order: number;
  step_type: string;
  content: string;
  clause_id?: string | null;
  violation_id?: string | null;
  section?: string | null;
  retrieved_doc?: string | null;
  verdict?: string | null;
  confidence?: number | null;
  latency_ms?: number | null;
  rag_passage?: string | null;
  created_at: string;
}

export interface BackendDecisionLogResponse {
  id: string;
  evaluation_id: string;
  violation_id: string;
  action: string;
  previous_status?: string | null;
  new_status: string;
  edited_text?: string | null;
  decision_note?: string | null;
  reviewer_id: string;
  reviewer_email: string;
  reviewer_name?: string | null;
  score_after?: number | null;
  created_at: string;
}

export interface BackendEvaluationDetailResponse {
  id: string;
  proposal_id: string;
  proposal_title?: string | null;
  parent_evaluation_id?: string | null;
  status: 'pending' | 'running' | 'completed' | 'failed';
  result: EvaluationResultType;
  original_result?: EvaluationResultType;
  compliance_score: number | null;
  original_score?: number | null;
  review_complete?: boolean;
  reviewed_at?: string | null;
  reviewed_by?: string | null;
  verification_hash?: string | null;
  summary?: string | null;
  model_name?: string | null;
  duration_ms?: number | null;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
  violation_count: number;
  clauses: ProposalClause[];
  agent_messages: AgentMessage[];
  violations: BackendViolationResponse[];
  reasoning_steps: BackendReasoningStepResponse[];
  decision_history?: BackendDecisionLogResponse[];
}

export interface BackendViolationDecisionResponse {
  violation: BackendViolationResponse;
  evaluation_id: string;
  compliance_score: number | null;
  original_score?: number | null;
  result: EvaluationResultType;
  original_result?: EvaluationResultType;
  review_complete: boolean;
  reviewed_at?: string | null;
  decision_log_id?: string | null;
}

export interface BackendProposalDetailResponse {
  id: string;
  user_id: string;
  title: string;
  counterparty?: string | null;
  author?: string | null;
  regulations?: string[] | null;
  source_filename?: string | null;
  structured_data?: Record<string, unknown> | null;
  created_at: string;
  raw_text?: string | null;
  clauses: ProposalClause[];
}

export interface BackendAuditLogRow {
  id: string;
  evaluation_id: string;
  proposal_id: string;
  title: string;
  category: string;
  frameworks: string[];
  score: number | null;
  status: string;
  updated: string;
  reviewer: string;
  hash: string;
  violation_count?: number;
  created_at: string;
}

export interface MappedWorkspaceEvaluation {
  meta: EvaluationMeta;
  doc: ProposalDocument;
  violations: Record<string, ViolationItem>;
  messages: AgentMessage[];
  reasoningSteps: ReasoningStep[];
  decisionHistory: DecisionHistoryItem[];
}

export function mapViolationResponse(v: BackendViolationResponse): ViolationItem {
  return {
    id: v.id,
    clauseId: v.clause_id || 'cl-1',
    section: v.section || 'Clause 1',
    severity: v.ui_severity === 'warning' ? 'warning' : 'violation',
    rawSeverity: v.severity,
    title: v.title || `${v.policy_name || 'Policy'} Conflict`,
    regulation: v.section_ref || v.policy_name || 'Active Policy',
    sourceSnippet: v.source_snippet || '',
    explanation: v.description,
    confidence: Number.isFinite(v.confidence) ? v.confidence : 90,
    scoreImpact: Number.isFinite(v.score_impact) ? v.score_impact : 10,
    status: v.status || 'open',
    editedText: v.edited_text || undefined,
    decisionNote: v.decision_note || undefined,
    reviewedBy: v.reviewed_by ?? null,
    reviewedByEmail: v.reviewed_by_email ?? null,
    reviewedAt: v.reviewed_at ?? null,
  };
}

export function mapReasoningStepResponse(s: BackendReasoningStepResponse): ReasoningStep {
  const verdict: ReasoningStep['verdict'] =
    s.verdict === 'violation' ||
    s.verdict === 'warning' ||
    s.verdict === 'compliant' ||
    s.verdict === 'info'
      ? s.verdict
      : 'info';
  return {
    id: s.id,
    stepNumber: s.step_order,
    clauseId: s.clause_id || '',
    violationId: s.violation_id ?? null,
    section: s.section || `Step ${s.step_order}`,
    retrievedDoc: s.retrieved_doc || '—',
    verdict,
    confidence: s.confidence ?? null,
    latency: s.latency_ms ? `${s.latency_ms}ms` : '—',
    summary: s.content,
    ragPassage: s.rag_passage || '',
  };
}

export function mapDecisionLogResponse(d: BackendDecisionLogResponse): DecisionHistoryItem {
  return {
    id: d.id,
    evaluationId: d.evaluation_id,
    violationId: d.violation_id,
    action: d.action,
    previousStatus: d.previous_status ?? null,
    newStatus: d.new_status,
    editedText: d.edited_text ?? null,
    decisionNote: d.decision_note ?? null,
    reviewerId: d.reviewer_id,
    reviewerEmail: d.reviewer_email,
    reviewerName: d.reviewer_name ?? null,
    scoreAfter: d.score_after ?? null,
    createdAt: d.created_at,
  };
}

export function mapAuditLogRow(r: BackendAuditLogRow): PastProposalRow {
  return {
    id: r.proposal_id || r.id,
    evaluationId: r.evaluation_id,
    proposalId: r.proposal_id || r.id,
    title: r.title,
    category: r.category,
    frameworks: r.frameworks?.length ? r.frameworks : ['Internal'],
    score: r.score,
    status: r.status,
    updated: r.updated,
    reviewer: r.reviewer,
    hash: r.hash,
    violationCount: r.violation_count ?? 0,
  };
}

export function mapEvaluationDetailToWorkspace(
  ev: BackendEvaluationDetailResponse,
  proposalMeta?: Partial<Pick<ProposalDocument, 'counterparty' | 'author' | 'regulations'>>
): MappedWorkspaceEvaluation {
  const violationsRecord: Record<string, ViolationItem> = {};
  for (const rawV of ev.violations || []) {
    const mapped = mapViolationResponse(rawV);
    violationsRecord[mapped.id] = mapped;
  }

  const regsFromViolations = Array.from(
    new Set(
      (ev.violations || [])
        .map((v) => v.policy_name)
        .filter((name): name is string => Boolean(name))
    )
  );

  const doc: ProposalDocument = {
    id: ev.proposal_id,
    title: ev.proposal_title || 'Compliance Review',
    counterparty: proposalMeta?.counterparty || 'Backend Evaluation',
    author: proposalMeta?.author || ev.model_name || 'PolicyPilot AI',
    createdAt: ev.created_at,
    regulations:
      proposalMeta?.regulations?.length
        ? proposalMeta.regulations
        : regsFromViolations.length
        ? regsFromViolations
        : ['Active Rules'],
    clauses: ev.clauses || [],
  };

  const meta: EvaluationMeta = {
    id: ev.id,
    proposalId: ev.proposal_id,
    parentEvaluationId: ev.parent_evaluation_id ?? null,
    status: ev.status,
    result: ev.result ?? null,
    originalResult: ev.original_result ?? ev.result ?? null,
    complianceScore: ev.compliance_score ?? null,
    originalScore: ev.original_score ?? ev.compliance_score ?? null,
    reviewComplete: Boolean(ev.review_complete),
    reviewedAt: ev.reviewed_at ?? null,
    reviewedBy: ev.reviewed_by ?? null,
    verificationHash: ev.verification_hash ?? null,
    summary: ev.summary ?? null,
    modelName: ev.model_name ?? null,
    durationMs: ev.duration_ms ?? null,
    errorMessage: ev.error_message ?? null,
    createdAt: ev.created_at,
    completedAt: ev.completed_at ?? null,
  };

  return {
    meta,
    doc,
    violations: violationsRecord,
    messages: ev.agent_messages || [],
    reasoningSteps: (ev.reasoning_steps || []).map(mapReasoningStepResponse),
    decisionHistory: (ev.decision_history || []).map(mapDecisionLogResponse),
  };
}

// ---------------------------------------------------------------------------
// Account & Usage
// ---------------------------------------------------------------------------

export async function fetchAccount(): Promise<AccountProfile> {
  const { account } = getBackendEndpoints();
  const { data } = await apiFetch<AccountProfile & { id: string }>(account);
  return {
    fullName: data.fullName,
    email: data.email,
    role: data.role,
    organization: data.organization,
    plan: data.plan,
  };
}

export async function updateAccount(
  updates: Partial<Pick<AccountProfile, 'fullName' | 'organization' | 'plan'>>
): Promise<AccountProfile> {
  const { account } = getBackendEndpoints();
  const { data } = await apiFetch<AccountProfile & { id: string }>(account, {
    method: 'PATCH',
    body: JSON.stringify(updates),
  });
  return {
    fullName: data.fullName,
    email: data.email,
    role: data.role,
    organization: data.organization,
    plan: data.plan,
  };
}

export async function fetchUsage(): Promise<UsageSummaryData> {
  const { usage } = getBackendEndpoints();
  const { data } = await apiFetch<UsageSummaryData>(usage);
  return data;
}

// ---------------------------------------------------------------------------
// Dashboard & Audit Logs
// ---------------------------------------------------------------------------

export async function fetchDashboardSummary(): Promise<DashboardSummaryData> {
  const { dashboardSummary } = getBackendEndpoints();
  const { data } = await apiFetch<{
    proposals_reviewed: number;
    compliance_rate: number;
    violations_caught: number;
    avg_review_time_seconds: number;
    active_rules_count: number;
    trend_data: Array<{ label: string; score: number; count: number }>;
    violation_breakdown: Array<{ label: string; count: number; pct: number; color: string }>;
    recent_proposals: BackendAuditLogRow[];
  }>(dashboardSummary);

  return {
    proposalsReviewed: data.proposals_reviewed,
    complianceRate: data.compliance_rate,
    violationsCaught: data.violations_caught,
    avgReviewTimeSeconds: data.avg_review_time_seconds,
    activeRulesCount: data.active_rules_count,
    trendData: data.trend_data || [],
    violationBreakdown: data.violation_breakdown || [],
    recentProposals: (data.recent_proposals || []).map(mapAuditLogRow),
  };
}

export async function fetchAuditLogs(framework?: string): Promise<PastProposalRow[]> {
  const { auditLogs } = getBackendEndpoints();
  const qs =
    framework && framework !== 'ALL'
      ? `?framework=${encodeURIComponent(framework)}`
      : '';
  const { data } = await apiFetch<BackendAuditLogRow[]>(`${auditLogs}${qs}`);
  return (data || []).map(mapAuditLogRow);
}

// ---------------------------------------------------------------------------
// Knowledge Base (Rules / Policies)
// ---------------------------------------------------------------------------

export async function fetchRules(includeInactive = true): Promise<RegulationItem[]> {
  const { rules } = getBackendEndpoints();
  const qs = includeInactive ? '?include_inactive=true' : '?include_inactive=false';
  const { data } = await apiFetch<RegulationItem[]>(`${rules}${qs}`);
  return data || [];
}

export async function searchRules(
  query: string,
  topK = 10,
  category?: string
): Promise<SemanticSearchResult[]> {
  const q = query.trim();
  if (!q) return [];
  const { rulesSearch } = getBackendEndpoints();
  const params = new URLSearchParams({ q, top_k: String(topK) });
  if (category?.trim()) params.set('category', category.trim());
  const { data } = await apiFetch<
    Array<SemanticSearchResult & { matched_terms?: string[] }>
  >(`${rulesSearch}?${params.toString()}`);
  return (data || []).map((item) => ({
    ...item,
    matchedTerms: item.matched_terms,
  }));
}

export async function createRule(payload: {
  code?: string;
  title: string;
  category: string;
  ruleText: string;
  keywords: string[];
  compliantTemplate?: string;
  rationale?: string;
  tags?: string[];
  status?: 'Active' | 'Paused';
}): Promise<RegulationItem> {
  const { rules } = getBackendEndpoints();
  const { data } = await apiFetch<RegulationItem>(rules, {
    method: 'POST',
    body: JSON.stringify({
      code: payload.code?.trim() || undefined,
      title: payload.title.trim(),
      category: payload.category.trim(),
      rule_text: payload.ruleText.trim(),
      keywords: payload.keywords,
      compliant_template: payload.compliantTemplate?.trim() || undefined,
      rationale: payload.rationale?.trim() || undefined,
      tags: payload.tags?.length ? payload.tags : ['Custom', 'Rule'],
      status: payload.status ?? 'Active',
    }),
  });
  return data;
}

export async function toggleRuleStatus(ruleId: string): Promise<RegulationItem> {
  const { rules } = getBackendEndpoints();
  const { data } = await apiFetch<RegulationItem>(`${rules}/${encodeURIComponent(ruleId)}/toggle`, {
    method: 'PATCH',
  });
  return data;
}

// ---------------------------------------------------------------------------
// Proposals & Evaluations
// ---------------------------------------------------------------------------

export async function fetchProposals(): Promise<BackendProposalDetailResponse[]> {
  const { proposals } = getBackendEndpoints();
  const { data } = await apiFetch<BackendProposalDetailResponse[]>(proposals);
  return data || [];
}

export async function createProposal(payload: {
  title: string;
  rawText: string;
  counterparty?: string;
  author?: string;
  regulations?: string[];
}): Promise<BackendProposalDetailResponse> {
  const { proposals } = getBackendEndpoints();
  const { data } = await apiFetch<BackendProposalDetailResponse>(proposals, {
    method: 'POST',
    body: JSON.stringify({
      title: payload.title,
      raw_text: payload.rawText,
      counterparty: payload.counterparty,
      author: payload.author,
      regulations: payload.regulations,
    }),
  });
  return data;
}

export async function uploadProposalFile(
  file: File,
  title?: string
): Promise<BackendProposalDetailResponse> {
  const { proposalsUpload } = getBackendEndpoints();
  const form = new FormData();
  form.append('file', file);
  if (title?.trim()) form.append('title', title.trim());
  const { data } = await apiFetch<BackendProposalDetailResponse>(proposalsUpload, {
    method: 'POST',
    body: form,
  });
  return data;
}

export async function draftProposalFromPrompt(
  prompt: string,
  save = true
): Promise<{
  title: string;
  counterparty: string;
  rawText: string;
  modelName: string;
  proposalId: string | null;
  clauses: ProposalClause[];
}> {
  const { proposalsDraft } = getBackendEndpoints();
  const { data } = await apiFetch<{
    title: string;
    counterparty: string;
    raw_text: string;
    model_name: string;
    proposal_id: string | null;
    clauses: ProposalClause[];
  }>(proposalsDraft, {
    method: 'POST',
    body: JSON.stringify({ prompt, save }),
  });
  return {
    title: data.title,
    counterparty: data.counterparty,
    rawText: data.raw_text,
    modelName: data.model_name,
    proposalId: data.proposal_id,
    clauses: data.clauses || [],
  };
}

export async function evaluateProposalById(
  proposalId: string,
  options: { topK?: number; category?: string | null } = {}
): Promise<{ httpStatus: number; evaluation: MappedWorkspaceEvaluation }> {
  const { proposals } = getBackendEndpoints();
  const { status, data } = await apiFetch<BackendEvaluationDetailResponse>(
    `${proposals}/${encodeURIComponent(proposalId)}/evaluate`,
    {
      method: 'POST',
      body: JSON.stringify({
        top_k: options.topK ?? 10,
        category: options.category ?? null,
      }),
    },
    { allowStatuses: [502] }
  );
  return {
    httpStatus: status,
    evaluation: mapEvaluationDetailToWorkspace(data),
  };
}

export async function evaluateProposalInline(payload: {
  proposalId?: string;
  title?: string;
  counterparty?: string;
  rawText?: string;
  topK?: number;
  category?: string | null;
}): Promise<{ httpStatus: number; evaluation: MappedWorkspaceEvaluation }> {
  const { evaluateProposal } = getBackendEndpoints();
  const { status, data } = await apiFetch<BackendEvaluationDetailResponse>(
    evaluateProposal,
    {
      method: 'POST',
      body: JSON.stringify({
        proposal_id: payload.proposalId,
        title: payload.title,
        counterparty: payload.counterparty,
        raw_text: payload.rawText,
        top_k: payload.topK ?? 10,
        category: payload.category ?? null,
      }),
    },
    { allowStatuses: [502] }
  );
  return {
    httpStatus: status,
    evaluation: mapEvaluationDetailToWorkspace(data, {
      counterparty: payload.counterparty,
    }),
  };
}

export async function fetchEvaluations(): Promise<BackendEvaluationDetailResponse[]> {
  const { evaluations } = getBackendEndpoints();
  const { data } = await apiFetch<BackendEvaluationDetailResponse[]>(evaluations);
  return data || [];
}

export async function fetchEvaluationDetail(
  evaluationId: string
): Promise<MappedWorkspaceEvaluation> {
  const { evaluations } = getBackendEndpoints();
  const { data } = await apiFetch<BackendEvaluationDetailResponse>(
    `${evaluations}/${encodeURIComponent(evaluationId)}`
  );
  return mapEvaluationDetailToWorkspace(data);
}

export async function submitViolationDecision(
  violationId: string,
  payload: {
    status: ViolationStatus | 'reopen';
    editedText?: string;
    decisionNote?: string;
  }
): Promise<{
  violation: ViolationItem;
  evaluationId: string;
  complianceScore: number | null;
  originalScore: number | null;
  result: EvaluationResultType;
  originalResult: EvaluationResultType;
  reviewComplete: boolean;
  reviewedAt: string | null;
  decisionLogId: string | null;
}> {
  const { violations } = getBackendEndpoints();
  const { data } = await apiFetch<BackendViolationDecisionResponse>(
    `${violations}/${encodeURIComponent(violationId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify({
        status: payload.status,
        edited_text: payload.editedText,
        decision_note: payload.decisionNote,
      }),
    }
  );
  return {
    violation: mapViolationResponse(data.violation),
    evaluationId: data.evaluation_id,
    complianceScore: data.compliance_score ?? null,
    originalScore: data.original_score ?? null,
    result: data.result ?? null,
    originalResult: data.original_result ?? null,
    reviewComplete: Boolean(data.review_complete),
    reviewedAt: data.reviewed_at ?? null,
    decisionLogId: data.decision_log_id ?? null,
  };
}

export async function acceptAllEvaluationFixes(
  evaluationId: string
): Promise<MappedWorkspaceEvaluation> {
  const { evaluations } = getBackendEndpoints();
  const { data } = await apiFetch<BackendEvaluationDetailResponse>(
    `${evaluations}/${encodeURIComponent(evaluationId)}/accept-all`,
    { method: 'POST' }
  );
  return mapEvaluationDetailToWorkspace(data);
}

export async function fetchEvaluationDecisions(
  evaluationId: string
): Promise<DecisionHistoryItem[]> {
  const { evaluations } = getBackendEndpoints();
  const { data } = await apiFetch<BackendDecisionLogResponse[]>(
    `${evaluations}/${encodeURIComponent(evaluationId)}/decisions`
  );
  return (data || []).map(mapDecisionLogResponse);
}

export async function reevaluateEvaluation(
  evaluationId: string,
  options: { title?: string; topK?: number; category?: string | null; notes?: string } = {}
): Promise<{ httpStatus: number; evaluation: MappedWorkspaceEvaluation }> {
  const { evaluations } = getBackendEndpoints();
  const { status, data } = await apiFetch<BackendEvaluationDetailResponse>(
    `${evaluations}/${encodeURIComponent(evaluationId)}/reevaluate`,
    {
      method: 'POST',
      body: JSON.stringify({
        title: options.title,
        top_k: options.topK ?? 10,
        category: options.category ?? null,
        notes: options.notes,
      }),
    },
    { allowStatuses: [502] }
  );
  return {
    httpStatus: status,
    evaluation: mapEvaluationDetailToWorkspace(data),
  };
}

export async function rewriteClauseApi(payload: {
  clauseText: string;
  violationId?: string;
  ruleCitation?: string;
  rationale?: string;
  suggestedTemplate?: string;
}): Promise<{
  originalText: string;
  rewrittenText: string;
  explanation: string;
  modelName: string;
  creditsUsed: number;
}> {
  const { rewriteClause } = getBackendEndpoints();
  const { data } = await apiFetch<{
    original_text: string;
    rewritten_text: string;
    explanation: string;
    model_name: string;
    credits_used: number;
  }>(rewriteClause, {
    method: 'POST',
    body: JSON.stringify({
      clause_text: payload.clauseText,
      violation_id: payload.violationId,
      rule_citation: payload.ruleCitation,
      rationale: payload.rationale,
      suggested_template: payload.suggestedTemplate,
    }),
  });
  return {
    originalText: data.original_text,
    rewrittenText: data.rewritten_text,
    explanation: data.explanation,
    modelName: data.model_name,
    creditsUsed: data.credits_used,
  };
}

export async function fetchEvaluationReport(
  evaluationId: string
): Promise<ComplianceReportData> {
  const { evaluations } = getBackendEndpoints();
  const { data } = await apiFetch<{
    platform: string;
    evaluationId: string;
    proposalId: string;
    title: string;
    complianceScore: number | null;
    result: EvaluationResultType;
    verificationHash: string;
    timestamp: string;
    clausesAudited: number;
    clauses: ProposalClause[];
    violationsSummary: BackendViolationResponse[];
    finalDocument: string;
  }>(`${evaluations}/${encodeURIComponent(evaluationId)}/report`);
  return {
    ...data,
    violationsSummary: (data.violationsSummary || []).map(mapViolationResponse),
  };
}

// ---------------------------------------------------------------------------
// 3-Step Compliance Studio
// ---------------------------------------------------------------------------

export async function fetchStudioAgents(): Promise<StudioPolicyAgent[]> {
  const { studioAgents } = getBackendEndpoints();
  const { data } = await apiFetch<StudioPolicyAgent[]>(studioAgents);
  return data || [];
}

export async function createStudioAgentFromDoc(payload: {
  name: string;
  sourceDocName: string;
  rawText: string;
}): Promise<{ agent: StudioPolicyAgent; rules: StudioRule[] }> {
  const { studioAgentFromDoc } = getBackendEndpoints();
  const { data } = await apiFetch<{ agent: StudioPolicyAgent; rules: StudioRule[] }>(
    studioAgentFromDoc,
    {
      method: 'POST',
      body: JSON.stringify({
        name: payload.name,
        source_doc_name: payload.sourceDocName,
        raw_text: payload.rawText,
      }),
    }
  );
  return data;
}

export async function deleteStudioAgentApi(agentId: string): Promise<void> {
  const { studioAgents } = getBackendEndpoints();
  await apiFetch<void>(`${studioAgents}/${encodeURIComponent(agentId)}`, {
    method: 'DELETE',
  });
}

export async function fetchStudioRules(agentId?: string): Promise<StudioRule[]> {
  const { studioRules } = getBackendEndpoints();
  const qs =
    agentId && agentId !== 'all' ? `?agent_id=${encodeURIComponent(agentId)}` : '';
  const { data } = await apiFetch<StudioRule[]>(`${studioRules}${qs}`);
  return data || [];
}

export async function createStudioRuleApi(
  payload: Omit<StudioRule, 'id'>
): Promise<StudioRule> {
  const { studioRules } = getBackendEndpoints();
  const { data } = await apiFetch<StudioRule>(studioRules, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  return data;
}

export async function updateStudioRuleApi(
  ruleId: string,
  payload: Partial<Omit<StudioRule, 'id' | 'agentId' | 'agentName'>>
): Promise<StudioRule> {
  const { studioRules } = getBackendEndpoints();
  const { data } = await apiFetch<StudioRule>(
    `${studioRules}/${encodeURIComponent(ruleId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }
  );
  return data;
}

export async function deleteStudioRuleApi(ruleId: string): Promise<void> {
  const { studioRules } = getBackendEndpoints();
  await apiFetch<void>(`${studioRules}/${encodeURIComponent(ruleId)}`, {
    method: 'DELETE',
  });
}

export async function synthesizeStudioRuleApi(
  prompt: string
): Promise<PendingAiRuleProposal> {
  const { studioSynthesizeRule } = getBackendEndpoints();
  const { data } = await apiFetch<PendingAiRuleProposal & { model_name?: string }>(
    studioSynthesizeRule,
    {
      method: 'POST',
      body: JSON.stringify({ prompt }),
    }
  );
  return {
    engineLabel: data.engineLabel,
    title: data.title,
    citation: data.citation,
    severity: data.severity,
    triggers: data.triggers,
    suggestedFix: data.suggestedFix,
    rationale: data.rationale,
    command: data.command,
    modelName: data.model_name,
  };
}

export async function fetchStudioDocuments(): Promise<StudioDocument[]> {
  const { studioDocuments } = getBackendEndpoints();
  const { data } = await apiFetch<StudioDocument[]>(studioDocuments);
  return data || [];
}

export async function createStudioDocumentApi(
  payload: Omit<StudioDocument, 'id'>
): Promise<StudioDocument> {
  const { studioDocuments } = getBackendEndpoints();
  const { data } = await apiFetch<StudioDocument>(studioDocuments, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  return data;
}

export async function evaluateStudioDocumentApi(payload: {
  documentId?: string;
  name?: string;
  content?: string;
  agentId?: string;
}): Promise<{
  documentName: string;
  score: number;
  evaluations: StudioClauseEvaluation[];
  violationCount: number;
  warningCount: number;
}> {
  const { studioEvaluate } = getBackendEndpoints();
  const { data } = await apiFetch<{
    document_name: string;
    score: number;
    evaluations: StudioClauseEvaluation[];
    violation_count: number;
    warning_count: number;
  }>(studioEvaluate, {
    method: 'POST',
    body: JSON.stringify({
      document_id: payload.documentId,
      name: payload.name,
      content: payload.content,
      agent_id: payload.agentId && payload.agentId !== 'all' ? payload.agentId : undefined,
    }),
  });
  return {
    documentName: data.document_name,
    score: data.score,
    evaluations: data.evaluations || [],
    violationCount: data.violation_count,
    warningCount: data.warning_count,
  };
}

export async function fetchStudioLogs(): Promise<StudioAuditLog[]> {
  const { studioLogs } = getBackendEndpoints();
  const { data } = await apiFetch<StudioAuditLog[]>(studioLogs);
  return data || [];
}

// ---------------------------------------------------------------------------
// Pure document assembly helper (replaces legacy complianceEngine import)
// ---------------------------------------------------------------------------

export function buildFinalDocumentText(
  doc: ProposalDocument,
  violations: Record<string, ViolationItem>
): string {
  return doc.clauses
    .map((c) => {
      const relatedIds =
        c.violationIds && c.violationIds.length > 0
          ? c.violationIds
          : c.violationId
          ? [c.violationId]
          : [];
      let text = c.text;
      for (const vid of relatedIds) {
        const v = violations[vid];
        if (!v) continue;
        if (v.status === 'edited' && v.editedText) {
          text = v.editedText;
          break;
        }
        if (v.status === 'accepted' && c.fixedText) {
          text = c.fixedText;
        }
      }
      return `${c.section}\n${text}`;
    })
    .join('\n\n');
}
