import assert from 'node:assert/strict';
import { beforeEach, describe, it } from 'node:test';

// Minimal Web Storage shim for Node test runtime
class MemoryStorage implements Storage {
  private store = new Map<string, string>();
  get length(): number {
    return this.store.size;
  }
  clear(): void {
    this.store.clear();
  }
  getItem(key: string): string | null {
    return this.store.has(key) ? this.store.get(key)! : null;
  }
  key(index: number): string | null {
    return Array.from(this.store.keys())[index] ?? null;
  }
  removeItem(key: string): void {
    this.store.delete(key);
  }
  setItem(key: string, value: string): void {
    this.store.set(key, String(value));
  }
}

const sessionStore = new MemoryStorage();
const localStore = new MemoryStorage();
(globalThis as unknown as { sessionStorage: Storage }).sessionStorage = sessionStore;
(globalThis as unknown as { localStorage: Storage }).localStorage = localStore;

import {
  acceptAllEvaluationFixes,
  ApiError,
  buildFinalDocumentText,
  createProposal,
  createRule,
  createStudioAgentFromDoc,
  createStudioDocumentApi,
  createStudioRuleApi,
  deleteStudioAgentApi,
  deleteStudioRuleApi,
  draftProposalFromPrompt,
  evaluateProposalById,
  evaluateProposalInline,
  evaluateStudioDocumentApi,
  fetchAccount,
  fetchAuditLogs,
  fetchDashboardSummary,
  fetchEvaluationDecisions,
  fetchEvaluationDetail,
  fetchEvaluationReport,
  fetchEvaluations,
  fetchRules,
  fetchStudioAgents,
  fetchStudioDocuments,
  fetchStudioLogs,
  fetchStudioRules,
  fetchUsage,
  mapAuditLogRow,
  mapEvaluationDetailToWorkspace,
  mapReasoningStepResponse,
  mapViolationResponse,
  reevaluateEvaluation,
  rewriteClauseApi,
  searchRules,
  setUnauthorizedHandler,
  submitViolationDecision,
  synthesizeStudioRuleApi,
  toggleRuleStatus,
  updateAccount,
  updateStudioRuleApi,
} from '../src/services/apiClient';
import {
  AuthError,
  clearSession,
  getCurrentSession,
  login,
  logout,
  register,
  restoreSession,
  updateSessionProfile,
} from '../src/services/authService';
import { testBackendConnection } from '../src/services/backendConfig';

interface RecordedCall {
  url: string;
  method: string;
  headers: Record<string, string>;
  body: unknown;
}

const calls: RecordedCall[] = [];
type MockHandler = (req: RecordedCall) => { status: number; body?: unknown };
let mockHandler: MockHandler = () => ({ status: 200, body: {} });

function makeJwt(expOffsetSeconds = 3600): string {
  const header = Buffer.from(JSON.stringify({ alg: 'HS256', typ: 'JWT' })).toString('base64url');
  const payload = Buffer.from(
    JSON.stringify({ sub: 'u-1', exp: Math.floor(Date.now() / 1000) + expOffsetSeconds })
  ).toString('base64url');
  return `${header}.${payload}.sig`;
}

function installFetchMock() {
  globalThis.fetch = (async (input: string | URL | Request, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
    const method = (init?.method || 'GET').toUpperCase();
    const rawHeaders = init?.headers;
    const headers: Record<string, string> = {};
    if (rawHeaders instanceof Headers) {
      rawHeaders.forEach((v, k) => {
        headers[k.toLowerCase()] = v;
      });
    } else if (Array.isArray(rawHeaders)) {
      for (const [k, v] of rawHeaders) {
        headers[k.toLowerCase()] = v;
      }
    } else if (rawHeaders) {
      for (const [k, v] of Object.entries(rawHeaders)) {
        headers[k.toLowerCase()] = String(v);
      }
    }

    let body: unknown = undefined;
    if (typeof init?.body === 'string') {
      try {
        body = JSON.parse(init.body);
      } catch {
        body = init.body;
      }
    } else if (init?.body !== undefined) {
      body = init.body;
    }

    const rec: RecordedCall = { url, method, headers, body };
    calls.push(rec);
    const res = mockHandler(rec);
    const text = res.body === undefined ? '' : JSON.stringify(res.body);
    return new Response(text || null, {
      status: res.status,
      headers: res.body === undefined ? {} : { 'Content-Type': 'application/json' },
    });
  }) as typeof fetch;
}

beforeEach(() => {
  calls.length = 0;
  sessionStore.clear();
  localStore.clear();
  clearSession();
  setUnauthorizedHandler(null);
  installFetchMock();
});

describe('authService real JWT integration', () => {
  it('registers via POST /api/auth/register then logs in via POST /api/auth/login', async () => {
    const token = makeJwt(3600);
    mockHandler = (req) => {
      if (req.url === '/api/auth/register') {
        return {
          status: 201,
          body: {
            id: 'u-1',
            email: 'tester@example.com',
            full_name: 'Test User',
            organization: 'Acme',
            role: 'reviewer',
            plan: 'Starter',
          },
        };
      }
      if (req.url === '/api/auth/login') {
        return {
          status: 200,
          body: {
            access_token: token,
            token_type: 'bearer',
            user: {
              id: 'u-1',
              email: 'tester@example.com',
              full_name: 'Test User',
              organization: 'Acme',
              role: 'reviewer',
              plan: 'Starter',
            },
          },
        };
      }
      return { status: 404, body: { detail: 'not found' } };
    };

    const session = await register({
      email: 'tester@example.com',
      password: 'password123',
      fullName: 'Test User',
      organization: 'Acme',
    });

    assert.equal(calls.length, 2);
    assert.equal(calls[0].url, '/api/auth/register');
    assert.equal(calls[0].method, 'POST');
    assert.equal(calls[1].url, '/api/auth/login');
    assert.equal(session.accessToken, token);
    assert.equal(session.user.role, 'reviewer');
    assert.equal(getCurrentSession()?.accessToken, token);
  });

  it('rejects invalid login with AuthError', async () => {
    mockHandler = () => ({ status: 401, body: { detail: 'Invalid email or password' } });
    await assert.rejects(
      () => login({ email: 'bad@example.com', password: 'wrongpassword' }),
      (err: unknown) => err instanceof AuthError && err.message.includes('Invalid email')
    );
  });

  it('restores valid session via GET /api/auth/me and clears on 401', async () => {
    const token = makeJwt(3600);
    mockHandler = (req) => {
      if (req.url === '/api/auth/login') {
        return {
          status: 200,
          body: {
            access_token: token,
            token_type: 'bearer',
            user: { id: 'u-2', email: 'admin@example.com', role: 'admin', full_name: 'Admin' },
          },
        };
      }
      if (req.url === '/api/auth/me') {
        assert.equal(req.headers.authorization, `Bearer ${token}`);
        return {
          status: 200,
          body: { id: 'u-2', email: 'admin@example.com', role: 'admin', full_name: 'Admin Updated' },
        };
      }
      return { status: 404 };
    };

    await login({ email: 'admin@example.com', password: 'password123' });
    const restored = await restoreSession();
    assert.equal(restored?.user.fullName, 'Admin Updated');

    mockHandler = () => ({ status: 401, body: { detail: 'expired' } });
    const expired = await restoreSession();
    assert.equal(expired, null);
    assert.equal(getCurrentSession(), null);
  });

  it('updates session profile and clears on logout', async () => {
    const token = makeJwt(3600);
    mockHandler = () => ({
      status: 200,
      body: {
        access_token: token,
        token_type: 'bearer',
        user: { id: 'u-3', email: 'user@example.com', role: 'reviewer', full_name: 'Initial' },
      },
    });
    await login({ email: 'user@example.com', password: 'password123' });
    updateSessionProfile({ fullName: 'Updated Name', organization: 'OrgX' });
    assert.equal(getCurrentSession()?.user.fullName, 'Updated Name');
    assert.equal(getCurrentSession()?.user.organization, 'OrgX');
    await logout();
    assert.equal(getCurrentSession(), null);
  });
});

describe('apiClient mappers and helpers', () => {
  it('maps violation reviewer metadata and reasoning info/null confidence', () => {
    const v = mapViolationResponse({
      id: 'v-1',
      policy_chunk_id: 'pc-1',
      policy_name: 'Corporate Policy',
      section_ref: 'Corporate Policy 2.2 (R-05)',
      clause_id: 'cl-1',
      title: 'Missing CFO approval',
      severity: 'high',
      ui_severity: 'violation',
      confidence: 91,
      section: 'Section 1',
      description: 'Purchase exceeds $100,000.',
      source_snippet: 'CFO must approve.',
      score_impact: 20,
      status: 'edited',
      edited_text: 'CFO approved.',
      decision_note: 'Verified offline.',
      reviewed_by: 'u-9',
      reviewed_by_email: 'lead@example.com',
      reviewed_at: '2026-12-01T10:00:00Z',
    });
    assert.equal(v.severity, 'violation');
    assert.equal(v.rawSeverity, 'high');
    assert.equal(v.reviewedByEmail, 'lead@example.com');

    const step = mapReasoningStepResponse({
      id: 's-1',
      step_order: 1,
      step_type: 'clause_check',
      clause_id: 'cl-1',
      section: 'Section 1',
      verdict: 'info',
      retrieved_doc: 'Corporate Policy 2.2 (R-05)',
      content: 'No violation matched.',
      confidence: null,
      latency_ms: 120,
      rag_passage: 'Passage text',
      created_at: '2026-12-01T10:00:00Z',
    });
    assert.equal(step.verdict, 'info');
    assert.equal(step.confidence, null);
  });

  it('maps nullable scores in audit logs and multi-violation workspace evaluations', () => {
    const row = mapAuditLogRow({
      id: 'PROP-1',
      evaluation_id: 'eval-1',
      proposal_id: 'prop-1',
      title: 'Unmatched Doc',
      category: 'procurement',
      frameworks: [],
      score: null,
      status: 'Out of Scope',
      updated: '2026-12-01',
      reviewer: 'tester@example.com',
      hash: 'abc123',
      violation_count: 0,
      created_at: '2026-12-01T12:00:00Z',
    });
    assert.equal(row.score, null);
    assert.equal(row.status, 'Out of Scope');

    const mapped = mapEvaluationDetailToWorkspace({
      id: 'eval-99',
      proposal_id: 'prop-99',
      proposal_title: 'Multi-Violation Draft',
      parent_evaluation_id: 'eval-98',
      status: 'completed',
      result: 'non_compliant',
      original_result: 'non_compliant',
      compliance_score: 60,
      original_score: 40,
      review_complete: false,
      model_name: 'gemini-3.5-flash-lite',
      created_at: '2026-12-01T12:00:00Z',
      violation_count: 2,
      clauses: [
        {
          id: 'cl-1',
          section: 'Clause 1',
          text: 'Buy $150,000 with one quote.',
          originalText: 'Buy $150,000 with one quote.',
          fixedText: 'Obtain 3 quotes and CFO approval.',
          status: 'violation',
          violationId: 'v-1',
          violationIds: ['v-1', 'v-2'],
          suggestedFixes: ['Obtain 3 quotes.', 'Add CFO approval.'],
        },
      ],
      violations: [
        {
          id: 'v-1',
          policy_chunk_id: 'pc-1',
          policy_name: 'Corporate Policy',
          section_ref: 'Corporate Policy 1.1 (R-01)',
          clause_id: 'cl-1',
          title: 'Missing quotes',
          severity: 'medium',
          ui_severity: 'warning',
          confidence: 88,
          section: 'Clause 1',
          description: 'Need 3 quotes.',
          source_snippet: 'At least three quotes.',
          score_impact: 10,
          status: 'accepted',
        },
        {
          id: 'v-2',
          policy_chunk_id: 'pc-2',
          policy_name: 'Corporate Policy',
          section_ref: 'Corporate Policy 2.2 (R-05)',
          clause_id: 'cl-1',
          title: 'Missing CFO',
          severity: 'high',
          ui_severity: 'violation',
          confidence: 95,
          section: 'Clause 1',
          description: 'Need CFO approval.',
          source_snippet: 'CFO approval required.',
          score_impact: 20,
          status: 'open',
        },
      ],
      agent_messages: [],
      reasoning_steps: [],
      decision_history: [
        {
          id: 'dh-1',
          evaluation_id: 'eval-99',
          violation_id: 'v-1',
          action: 'accepted',
          previous_status: 'open',
          new_status: 'accepted',
          edited_text: null,
          decision_note: null,
          reviewer_id: 'u-1',
          reviewer_email: 'rev@example.com',
          reviewer_name: 'Rev',
          score_after: 60,
          created_at: '2026-12-01T12:05:00Z',
        },
      ],
    });

    assert.equal(mapped.meta.originalScore, 40);
    assert.equal(mapped.meta.complianceScore, 60);
    assert.equal(mapped.doc.clauses[0].violationIds?.length, 2);
    assert.equal(mapped.doc.clauses[0].suggestedFixes?.length, 2);
    assert.equal(mapped.decisionHistory.length, 1);

    const finalDoc = buildFinalDocumentText(mapped.doc, mapped.violations);
    assert.ok(finalDoc.includes('Obtain 3 quotes and CFO approval.'));
  });
});

describe('all backend module API wrappers', () => {
  it('calls account, usage, dashboard, audit logs, and health endpoints', async () => {
    const token = makeJwt(3600);
    mockHandler = (req) => {
      if (req.url === '/api/auth/login') {
        return {
          status: 200,
          body: { access_token: token, token_type: 'bearer', user: { id: 'u-1', email: 'a@b.com', role: 'admin' } },
        };
      }
      if (req.url === '/api/account' && req.method === 'GET') {
        return { status: 200, body: { id: 'u-1', fullName: 'A', email: 'a@b.com', role: 'Admin', organization: 'Org', plan: 'Pro' } };
      }
      if (req.url === '/api/account' && req.method === 'PATCH') {
        return { status: 200, body: { id: 'u-1', fullName: 'B', email: 'a@b.com', role: 'Admin', organization: 'Org2', plan: 'Pro' } };
      }
      if (req.url === '/api/usage') {
        return { status: 200, body: { plan: 'Pro', status: 'Active', metrics: [{ id: 'm1', label: 'Rules', used: 20, limit: 100, unit: 'rules' }] } };
      }
      if (req.url === '/api/dashboard/summary') {
        return {
          status: 200,
          body: {
            proposals_reviewed: 5,
            compliance_rate: 60,
            violations_caught: 4,
            avg_review_time_seconds: 2.3,
            active_rules_count: 20,
            trend_data: [],
            violation_breakdown: [],
            recent_proposals: [],
          },
        };
      }
      if (req.url.startsWith('/api/audit-logs')) {
        return { status: 200, body: [] };
      }
      if (req.url === '/api/health') {
        return { status: 200, body: { status: 'ok', database: 'connected' } };
      }
      return { status: 404 };
    };

    await login({ email: 'a@b.com', password: 'password123' });
    const acc = await fetchAccount();
    assert.equal(acc.fullName, 'A');
    const updatedAcc = await updateAccount({ fullName: 'B', organization: 'Org2' });
    assert.equal(updatedAcc.organization, 'Org2');
    const usage = await fetchUsage();
    assert.equal(usage.metrics[0].used, 20);
    const dash = await fetchDashboardSummary();
    assert.equal(dash.activeRulesCount, 20);
    await fetchAuditLogs('Corporate Policy');
    assert.ok(calls.some((c) => c.url.includes('framework=Corporate%20Policy')));
    const health = await testBackendConnection();
    assert.equal(health.connected, true);
  });

  it('handles rules, search, proposals, evaluations (incl. 502), decisions, reevaluate, rewrite, report', async () => {
    const failedEval = {
      id: 'eval-fail',
      proposal_id: 'prop-1',
      proposal_title: 'Test',
      status: 'failed',
      result: 'failed',
      compliance_score: null,
      error_message: 'Sanitized LLM error',
      created_at: '2026-12-01T00:00:00Z',
      clauses: [],
      violations: [],
      agent_messages: [],
      reasoning_steps: [],
      decision_history: [],
    };
    mockHandler = (req) => {
      if (req.url.startsWith('/api/rules/search')) return { status: 200, body: [{ id: 'r1', matched_terms: ['cfo'], similarity: 95 }] };
      if (req.url === '/api/rules' && req.method === 'POST') return { status: 201, body: { id: 'r-new', code: 'NEW-1', status: 'Active' } };
      if (req.url.endsWith('/toggle')) return { status: 200, body: { id: 'r-new', code: 'NEW-1', status: 'Paused' } };
      if (req.url.startsWith('/api/rules')) return { status: 200, body: [] };
      if (req.url === '/api/proposals/draft') return { status: 200, body: { title: 'Draft', counterparty: 'AI', raw_text: 'Text', model_name: 'gemini', proposal_id: 'prop-1', clauses: [] } };
      if (req.url === '/api/proposals' && req.method === 'POST') return { status: 201, body: { id: 'prop-1' } };
      if (req.url === '/api/proposals/prop-1/evaluate') return { status: 502, body: failedEval };
      if (req.url === '/api/proposals/evaluate') return { status: 201, body: { ...failedEval, id: 'eval-ok', status: 'completed', result: 'compliant', compliance_score: 100, error_message: null } };
      if (req.url === '/api/evaluations') return { status: 200, body: [failedEval] };
      if (req.url === '/api/evaluations/eval-ok/decisions') return { status: 200, body: [{ id: 'd1', evaluation_id: 'eval-ok', violation_id: 'v1', action: 'reopen', previous_status: 'accepted', new_status: 'open', edited_text: null, decision_note: null, reviewer_id: 'u1', reviewer_email: 'a@b.com', reviewer_name: null, score_after: 70, created_at: '2026-12-01T00:00:00Z' }] };
      if (req.url === '/api/evaluations/eval-ok/accept-all') return { status: 200, body: { ...failedEval, id: 'eval-ok', status: 'completed', result: 'compliant', compliance_score: 95 } };
      if (req.url === '/api/evaluations/eval-ok/reevaluate') return { status: 502, body: failedEval };
      if (req.url === '/api/evaluations/eval-ok/report') return { status: 200, body: { platform: 'PolicyPilot', evaluationId: 'eval-ok', proposalId: 'prop-1', title: 'Test', complianceScore: null, result: 'out_of_scope', verificationHash: 'h', timestamp: 't', clausesAudited: 0, clauses: [], violationsSummary: [], finalDocument: '' } };
      if (req.url === '/api/evaluations/eval-ok') return { status: 200, body: { ...failedEval, id: 'eval-ok', status: 'completed', result: 'compliant', compliance_score: 100 } };
      if (req.url === '/api/violations/v1') return { status: 200, body: { violation: { id: 'v1', clause_id: 'c1', title: 'T', severity: 'high', confidence: 90, regulation: 'R', section: 'S', explanation: 'E', source_snippet: 'P', score_impact: 10, status: 'open' }, evaluation_id: 'eval-ok', compliance_score: 70, original_score: 60, result: 'non_compliant', original_result: 'non_compliant', review_complete: false } };
      if (req.url === '/api/proposals/rewrite') return { status: 200, body: { original_text: 'old', rewritten_text: 'new', explanation: 'fixed', model_name: 'gemini', credits_used: 1 } };
      return { status: 404 };
    };

    assert.deepEqual(await fetchRules(true), []);
    const sr = await searchRules('cfo', 5);
    assert.deepEqual(sr[0].matchedTerms, ['cfo']);
    assert.equal((await createRule({ title: 'T', category: 'procurement', ruleText: 'Rule', keywords: ['k'] })).code, 'NEW-1');
    assert.equal((await toggleRuleStatus('r-new')).status, 'Paused');
    assert.equal((await createProposal({ title: 'P', rawText: 'R' })).id, 'prop-1');
    assert.equal((await draftProposalFromPrompt('draft')).proposalId, 'prop-1');

    const failRes = await evaluateProposalById('prop-1');
    assert.equal(failRes.httpStatus, 502);
    assert.equal(failRes.evaluation.meta.status, 'failed');
    assert.equal(failRes.evaluation.meta.complianceScore, null);
    assert.equal(failRes.evaluation.meta.errorMessage, 'Sanitized LLM error');

    const okRes = await evaluateProposalInline({ title: 'T', rawText: 'R' });
    assert.equal(okRes.httpStatus, 201);
    assert.equal((await fetchEvaluations()).length, 1);
    assert.equal((await fetchEvaluationDetail('eval-ok')).meta.id, 'eval-ok');

    const dec = await submitViolationDecision('v1', { status: 'reopen' });
    assert.equal(dec.complianceScore, 70);
    assert.equal((await fetchEvaluationDecisions('eval-ok')).length, 1);
    assert.equal((await acceptAllEvaluationFixes('eval-ok')).meta.complianceScore, 95);
    const reeval = await reevaluateEvaluation('eval-ok');
    assert.equal(reeval.httpStatus, 502);
    assert.equal((await rewriteClauseApi({ clauseText: 'old', violationId: 'v1' })).rewrittenText, 'new');
    const report = await fetchEvaluationReport('eval-ok');
    assert.equal(report.complianceScore, null);
  });

  it('calls all Studio endpoints and invokes unauthorized handler on 401', async () => {
    mockHandler = (req) => {
      if (req.url === '/api/studio/agents' && req.method === 'GET') return { status: 200, body: [] };
      if (req.url === '/api/studio/agents/from-document') return { status: 201, body: { agent: { id: 'a1', name: 'Agent' }, rules: [] } };
      if (req.url === '/api/studio/agents/a1' && req.method === 'DELETE') return { status: 204 };
      if (req.url.startsWith('/api/studio/rules') && req.method === 'GET') return { status: 200, body: [] };
      if (req.url === '/api/studio/rules/synthesize') return { status: 200, body: { engineLabel: 'AI', title: 'R', citation: 'C', severity: 'warning', triggers: ['t'], suggestedFix: 'f', rationale: 'r', command: 'cmd', model_name: 'gemini' } };
      if (req.url === '/api/studio/rules' && req.method === 'POST') return { status: 201, body: { id: 'sr1' } };
      if (req.url === '/api/studio/rules/sr1' && req.method === 'PATCH') return { status: 200, body: { id: 'sr1', enabled: false } };
      if (req.url === '/api/studio/rules/sr1' && req.method === 'DELETE') return { status: 204 };
      if (req.url === '/api/studio/documents' && req.method === 'GET') return { status: 200, body: [] };
      if (req.url === '/api/studio/documents' && req.method === 'POST') return { status: 201, body: { id: 'd1' } };
      if (req.url === '/api/studio/evaluate') return { status: 200, body: { document_name: 'D', score: 85, evaluations: [], violation_count: 1, warning_count: 0 } };
      if (req.url === '/api/studio/logs') return { status: 200, body: [] };
      return { status: 401, body: { detail: 'Unauthorized' } };
    };

    assert.deepEqual(await fetchStudioAgents(), []);
    assert.equal((await createStudioAgentFromDoc({ name: 'Agent', sourceDocName: 'p.txt', rawText: 'rule' })).agent.id, 'a1');
    await deleteStudioAgentApi('a1');
    assert.deepEqual(await fetchStudioRules('all'), []);
    assert.equal((await synthesizeStudioRuleApi('prompt')).modelName, 'gemini');
    assert.equal((await createStudioRuleApi({ title: 'T', citation: 'C', severity: 'warning', enabled: true, triggers: ['t'], suggestedFix: 'f', rationale: 'r' })).id, 'sr1');
    assert.equal((await updateStudioRuleApi('sr1', { enabled: false })).enabled, false);
    await deleteStudioRuleApi('sr1');
    assert.deepEqual(await fetchStudioDocuments(), []);
    assert.equal((await createStudioDocumentApi({ name: 'D', tag: 'Draft', content: 'C' })).id, 'd1');
    assert.equal((await evaluateStudioDocumentApi({ content: 'C' })).score, 85);
    assert.deepEqual(await fetchStudioLogs(), []);

    let unauthTriggered = false;
    setUnauthorizedHandler(() => {
      unauthTriggered = true;
    });
    mockHandler = () => ({ status: 401, body: { detail: 'Invalid token' } });
    await assert.rejects(
      () => fetchAccount(),
      (err: unknown) => err instanceof ApiError && err.status === 401
    );
    assert.equal(unauthTriggered, true);
  });
});
