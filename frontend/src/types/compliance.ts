export type AppScreen =
  | 'landing'
  | 'login'
  | 'register'
  | 'studio'
  | 'workspace'
  | 'dashboard'
  | 'new'
  | 'knowledge'
  | 'audit';

export type UserRole = 'reviewer' | 'admin';

export interface AuthUser {
  id: string;
  email: string;
  fullName: string;
  organization: string;
  role: UserRole;
  plan: string;
  createdAt?: string;
}

export interface AuthSession {
  user: AuthUser;
  accessToken: string;
  tokenType: 'Bearer';
  expiresAt: string;
}

export type ViolationStatus = 'open' | 'accepted' | 'edited' | 'rejected';

export type EvaluationResultType =
  | 'compliant'
  | 'non_compliant'
  | 'needs_review'
  | 'out_of_scope'
  | null;

export interface StudioRule {
  id: string;
  title: string;
  citation: string;
  severity: 'violation' | 'warning';
  enabled: boolean;
  triggers: string[];
  suggestedFix: string;
  rationale: string;
  agentId?: string | null;
  agentName?: string | null;
}

export interface StudioPolicyAgent {
  id: string;
  name: string;
  sourceDocName: string;
  description: string;
  createdAt: string;
  isBuiltIn?: boolean;
}

export interface PendingAiRuleProposal {
  engineLabel: string;
  title: string;
  citation: string;
  severity: 'violation' | 'warning';
  triggers: string[];
  suggestedFix: string;
  rationale: string;
  command: string;
  modelName?: string;
}

export interface StudioDocument {
  id: string;
  name: string;
  tag: string;
  content: string;
}

export interface StudioAuditLog {
  time: string;
  actor: string;
  text: string;
}

export interface StudioClauseEvaluation {
  index: number;
  label: string;
  text: string;
  status: 'compliant' | 'violation' | 'warning';
  matches: StudioRule[];
  primaryRule: StudioRule | null;
  suggestedRewrite: string;
}

export interface RegulationPassage {
  id: string;
  article: string;
  title: string;
  text: string;
  keywords: string[];
  compliantTemplate?: string;
  rationale?: string;
}

export interface RegulationItem {
  id: string;
  code: string;
  title: string;
  category: string;
  chunks: number;
  lastUpdated: string;
  status: 'Active' | 'Paused';
  tags: string[];
  passages: RegulationPassage[];
}

export interface ProposalClause {
  id: string;
  section: string;
  text: string;
  originalText?: string;
  fixedText?: string;
  status: 'compliant' | 'violation' | 'warning';
  violationId: string | null;
  violationIds?: string[];
  suggestedFixes?: string[];
}

export interface ProposalDocument {
  id: string;
  title: string;
  counterparty: string;
  author: string;
  createdAt: string;
  regulations: string[];
  clauses: ProposalClause[];
}

export interface ViolationItem {
  id: string;
  clauseId: string;
  section: string;
  severity: 'violation' | 'warning';
  rawSeverity?: string;
  title: string;
  regulation: string;
  sourceSnippet: string;
  explanation: string;
  confidence: number;
  scoreImpact: number;
  status: ViolationStatus;
  editedText?: string;
  decisionNote?: string;
  reviewedBy?: string | null;
  reviewedByEmail?: string | null;
  reviewedAt?: string | null;
}

export interface DecisionHistoryItem {
  id: string;
  evaluationId: string;
  violationId: string;
  action: string;
  previousStatus: string | null;
  newStatus: string;
  editedText: string | null;
  decisionNote: string | null;
  reviewerId: string;
  reviewerEmail: string;
  reviewerName: string | null;
  scoreAfter: number | null;
  createdAt: string;
}

export interface EvaluationMeta {
  id: string;
  proposalId: string;
  parentEvaluationId: string | null;
  status: 'pending' | 'running' | 'completed' | 'failed';
  result: EvaluationResultType;
  originalResult: EvaluationResultType;
  complianceScore: number | null;
  originalScore: number | null;
  reviewComplete: boolean;
  reviewedAt: string | null;
  reviewedBy: string | null;
  verificationHash: string | null;
  summary: string | null;
  modelName: string | null;
  durationMs: number | null;
  errorMessage: string | null;
  createdAt: string;
  completedAt: string | null;
}

export interface AgentMessage {
  id: string;
  agent: 'worker' | 'policy' | 'user';
  name: string;
  role: string;
  timestamp: string;
  content: string;
  citation?: string | null;
  violationId?: string;
  whySummary?: string;
}

export interface ReasoningStep {
  id: string;
  stepNumber: number;
  clauseId: string;
  violationId: string | null;
  section: string;
  retrievedDoc: string;
  verdict: 'compliant' | 'violation' | 'warning' | 'info';
  confidence: number | null;
  latency: string;
  summary: string;
  ragPassage: string;
}

export interface PastProposalRow {
  id: string;
  evaluationId?: string;
  proposalId?: string;
  title: string;
  category: string;
  frameworks: string[];
  score: number | null;
  status: string;
  updated: string;
  reviewer: string;
  hash: string;
  violationCount?: number;
}

export interface SemanticSearchResult extends RegulationPassage {
  regCode: string;
  regTitle: string;
  similarity: number;
  matchedTerms?: string[];
}

export interface DashboardTrendPoint {
  label: string;
  score: number;
  count: number;
}

export interface DashboardBreakdownItem {
  label: string;
  count: number;
  pct: number;
  color: string;
}

export interface DashboardSummaryData {
  proposalsReviewed: number;
  complianceRate: number;
  violationsCaught: number;
  avgReviewTimeSeconds: number;
  activeRulesCount: number;
  trendData: DashboardTrendPoint[];
  violationBreakdown: DashboardBreakdownItem[];
  recentProposals: PastProposalRow[];
}

export interface UsageSummaryData {
  plan: string;
  status: string;
  metrics: Array<{
    id: string;
    label: string;
    used: number;
    limit: number;
    unit: string;
  }>;
}

export interface ComplianceReportData {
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
  violationsSummary: ViolationItem[];
  finalDocument: string;
}
