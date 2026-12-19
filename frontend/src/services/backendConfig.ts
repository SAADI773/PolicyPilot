export interface AccountProfile {
  fullName: string;
  email: string;
  role: string;
  organization: string;
  plan: string;
}

export interface UsageMetric {
  id: string;
  label: string;
  used: number;
  limit: number;
  unit: string;
}

export const DEFAULT_ACCOUNT_PROFILE: AccountProfile = {
  fullName: '',
  email: '',
  role: 'Reviewer',
  organization: '',
  plan: 'Team Pro',
};

const STORAGE_BASE_URL_KEY = 'policypilot_api_base_url';

export function getApiBaseUrl(): string {
  const envUrl =
    typeof import.meta !== 'undefined' && import.meta.env
      ? (import.meta.env.VITE_API_BASE_URL as string | undefined)
      : undefined;
  try {
    const saved = localStorage.getItem(STORAGE_BASE_URL_KEY);
    if (saved && saved.trim()) return saved.trim().replace(/\/+$/, '');
  } catch {
    // ignore storage errors in sandboxed frames
  }
  return (envUrl && envUrl.trim() ? envUrl.trim() : '/api').replace(/\/+$/, '');
}

export function setApiBaseUrl(url: string): string {
  const normalized = (url.trim() || '/api').replace(/\/+$/, '');
  try {
    localStorage.setItem(STORAGE_BASE_URL_KEY, normalized);
  } catch {
    // ignore storage errors
  }
  return normalized;
}

/**
 * REST endpoints exposed by the PolicyPilot FastAPI backend under /api/*.
 */
export function getBackendEndpoints() {
  const base = getApiBaseUrl();
  return {
    health: `${base}/health`,
    authLogin: `${base}/auth/login`,
    authRegister: `${base}/auth/register`,
    authMe: `${base}/auth/me`,
    authUsers: `${base}/auth/users`,
    account: `${base}/account`,
    usage: `${base}/usage`,
    dashboardSummary: `${base}/dashboard/summary`,
    rules: `${base}/rules`,
    rulesSearch: `${base}/rules/search`,
    policies: `${base}/policies`,
    policiesSearch: `${base}/policies/search`,
    proposals: `${base}/proposals`,
    proposalsUpload: `${base}/proposals/upload`,
    proposalsDraft: `${base}/proposals/draft`,
    evaluateProposal: `${base}/proposals/evaluate`,
    rewriteClause: `${base}/proposals/rewrite`,
    evaluations: `${base}/evaluations`,
    violations: `${base}/violations`,
    auditLogs: `${base}/audit-logs`,
    studioAgents: `${base}/studio/agents`,
    studioAgentFromDoc: `${base}/studio/agents/from-document`,
    studioRules: `${base}/studio/rules`,
    studioSynthesizeRule: `${base}/studio/rules/synthesize`,
    studioDocuments: `${base}/studio/documents`,
    studioEvaluate: `${base}/studio/evaluate`,
    studioLogs: `${base}/studio/logs`,
  };
}

export async function testBackendConnection(): Promise<{
  connected: boolean;
  message: string;
}> {
  const { health } = getBackendEndpoints();
  try {
    const controller = new AbortController();
    const timer = globalThis.setTimeout(() => controller.abort(), 3500);
    const res = await fetch(health, {
      method: 'GET',
      signal: controller.signal,
    });
    globalThis.clearTimeout(timer);
    if (res.ok) {
      let dbNote = '';
      try {
        const data = (await res.json()) as { database?: string };
        if (data?.database) dbNote = ` · database: ${data.database}`;
      } catch {
        // ignore JSON parse issues
      }
      return {
        connected: true,
        message: `Connected to FastAPI backend at ${health} (HTTP ${res.status}${dbNote}).`,
      };
    }
    return {
      connected: false,
      message: `Backend responded with HTTP ${res.status} at ${health}.`,
    };
  } catch {
    return {
      connected: false,
      message: `Cannot reach backend at ${health}. Ensure FastAPI is running or update VITE_API_BASE_URL.`,
    };
  }
}
