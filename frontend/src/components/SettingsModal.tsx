import { FormEvent, useEffect, useState } from 'react';
import {
  Activity,
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  Database,
  Loader2,
  LogIn,
  LogOut,
  Server,
  Shield,
  ShieldCheck,
  User,
  UserCheck,
  X,
} from 'lucide-react';
import {
  AccountProfile,
  getApiBaseUrl,
  getBackendEndpoints,
  setApiBaseUrl,
  testBackendConnection,
} from '../services/backendConfig';
import { fetchUsage } from '../services/apiClient';
import { AuthUser, UsageSummaryData, UserRole } from '../types/compliance';

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
  account: AccountProfile;
  currentUser: AuthUser | null;
  userRole: UserRole;
  onSaveAccount: (next: AccountProfile) => Promise<void>;
  onOpenLogin: () => void;
  onLogout: () => void;
  onShowToast: (msg: string) => void;
}

type SettingsTab = 'account' | 'usage' | 'backend';

const BAR_COLORS = [
  'bg-indigo-600',
  'bg-emerald-500',
  'bg-violet-500',
  'bg-amber-500',
];

export function SettingsModal({
  open,
  onClose,
  account,
  currentUser,
  userRole,
  onSaveAccount,
  onOpenLogin,
  onLogout,
  onShowToast,
}: SettingsModalProps) {
  const [tab, setTab] = useState<SettingsTab>('account');
  const [draftAccount, setDraftAccount] = useState<AccountProfile>(account);
  const [savingAccount, setSavingAccount] = useState(false);
  const [accountError, setAccountError] = useState<string | null>(null);
  const [apiBaseInput, setApiBaseInput] = useState<string>(() => getApiBaseUrl());

  const [usageData, setUsageData] = useState<UsageSummaryData | null>(null);
  const [usageLoading, setUsageLoading] = useState(false);
  const [usageError, setUsageError] = useState<string | null>(null);

  const [testingConn, setTestingConn] = useState(false);
  const [connResult, setConnResult] = useState<{
    connected: boolean;
    message: string;
  } | null>(null);
  const [copiedEnv, setCopiedEnv] = useState(false);

  useEffect(() => {
    if (open) {
      setDraftAccount(account);
      setAccountError(null);
    }
  }, [account, open]);

  useEffect(() => {
    if (!open || tab !== 'usage' || !currentUser) return;
    let active = true;
    setUsageLoading(true);
    setUsageError(null);
    fetchUsage()
      .then((res) => {
        if (active) setUsageData(res);
      })
      .catch((err) => {
        if (active) {
          setUsageError(
            err instanceof Error ? err.message : 'Unable to load usage data.'
          );
        }
      })
      .finally(() => {
        if (active) setUsageLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, tab, currentUser]);

  if (!open) return null;

  const initials = (draftAccount.fullName || draftAccount.email || 'U')
    .split(/\s+/)
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  const envTemplate = `# Frontend (.env)
VITE_API_BASE_URL="${apiBaseInput || '/api'}"

# Backend (PolicyPilot/.env)
DB_HOST="localhost"
DB_PORT="3306"
DB_USER="root"
DB_PASSWORD="YOUR_MYSQL_PASSWORD"
DB_NAME="policypilot"
JWT_SECRET_KEY="YOUR_64_CHAR_SECRET"
LLM_PROVIDER="gemini"
GEMINI_API_KEY="YOUR_GEMINI_API_KEY"`;

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    if (!currentUser) {
      onShowToast('Please sign in to save account details');
      return;
    }
    setSavingAccount(true);
    setAccountError(null);
    try {
      await onSaveAccount(draftAccount);
      onShowToast('Account details saved');
    } catch (err) {
      setAccountError(
        err instanceof Error ? err.message : 'Failed to update account.'
      );
    } finally {
      setSavingAccount(false);
    }
  };

  const handleSaveEndpoint = () => {
    const saved = setApiBaseUrl(apiBaseInput);
    setApiBaseInput(saved);
    onShowToast(`Backend API base path set to ${saved}`);
  };

  const handleTestConnection = async () => {
    setApiBaseUrl(apiBaseInput);
    setTestingConn(true);
    const res = await testBackendConnection();
    setConnResult(res);
    setTestingConn(false);
  };

  const handleCopyEnv = async () => {
    try {
      await navigator.clipboard.writeText(envTemplate);
      setCopiedEnv(true);
      window.setTimeout(() => setCopiedEnv(false), 2000);
    } catch {
      setCopiedEnv(false);
    }
  };

  const endpoints = getBackendEndpoints();

  return (
    <div
      className="fixed inset-0 z-[55] flex items-center justify-center bg-slate-950/70 backdrop-blur-sm p-3 sm:p-4 animate-fadeIn"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-title"
        className="w-full max-w-4xl rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0F1524] text-slate-900 dark:text-slate-100 shadow-2xl overflow-hidden flex flex-col max-h-[90vh] sm:max-h-[88vh] animate-slideUp"
      >
        {/* Modal Header */}
        <div className="px-4 sm:px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3 bg-slate-50 dark:bg-slate-950/70">
          <div>
            <h2 id="settings-title" className="text-lg font-bold tracking-tight">
              Workspace Settings
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Manage your account, live usage limits, and FastAPI backend connection
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl hover:bg-slate-200 dark:hover:bg-slate-800 transition cursor-pointer"
            aria-label="Close settings"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body Split */}
        <div className="flex-1 grid md:grid-cols-12 overflow-hidden">
          <aside className="md:col-span-4 border-b md:border-b-0 md:border-r border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/40 p-2 sm:p-3 flex md:flex-col gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            <button
              type="button"
              onClick={() => setTab('account')}
              className={`flex-1 md:flex-none w-auto md:w-full px-3 py-2.5 rounded-xl text-left text-xs sm:text-sm font-semibold flex items-center justify-center md:justify-start gap-2 whitespace-nowrap transition cursor-pointer ${
                tab === 'account'
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-300 hover:bg-slate-200/60 dark:hover:bg-slate-800/70'
              }`}
            >
              <User className="h-4 w-4" />
              Account Details
            </button>

            <button
              type="button"
              onClick={() => setTab('usage')}
              className={`flex-1 md:flex-none w-auto md:w-full px-3 py-2.5 rounded-xl text-left text-xs sm:text-sm font-semibold flex items-center justify-center md:justify-start gap-2 whitespace-nowrap transition cursor-pointer ${
                tab === 'usage'
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-300 hover:bg-slate-200/60 dark:hover:bg-slate-800/70'
              }`}
            >
              <Activity className="h-4 w-4" />
              Usage &amp; Limits
            </button>

            <button
              type="button"
              onClick={() => setTab('backend')}
              className={`flex-1 md:flex-none w-auto md:w-full px-3 py-2.5 rounded-xl text-left text-xs sm:text-sm font-semibold flex items-center justify-center md:justify-start gap-2 whitespace-nowrap transition cursor-pointer ${
                tab === 'backend'
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-300 hover:bg-slate-200/60 dark:hover:bg-slate-800/70'
              }`}
            >
              <Database className="h-4 w-4" />
              Backend &amp; API Setup
            </button>
          </aside>

          <div className="md:col-span-8 p-4 sm:p-6 overflow-y-auto">
            {tab === 'account' && (
              <form onSubmit={(e) => void handleSaveProfile(e)} className="space-y-5">
                <div className="flex flex-wrap items-center gap-4 p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/60">
                  <div className="h-12 w-12 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white font-bold flex items-center justify-center text-base shrink-0">
                    {initials}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="font-bold text-base truncate">
                      {draftAccount.fullName || 'Signed Out'}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 truncate">
                      {draftAccount.email || 'Sign in to view account details'}
                      {draftAccount.plan ? ` · ${draftAccount.plan}` : ''}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-semibold capitalize ${
                        userRole === 'admin'
                          ? 'border-violet-500/30 bg-violet-500/10 text-violet-600 dark:text-violet-300'
                          : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                      }`}
                    >
                      {userRole === 'admin' ? (
                        <Shield className="h-3 w-3" />
                      ) : (
                        <UserCheck className="h-3 w-3" />
                      )}
                      {userRole}
                    </span>
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                      <ShieldCheck className="h-4 w-4" />
                      {currentUser ? 'Signed in' : 'Guest'}
                    </span>
                  </div>
                </div>

                <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-900/40 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-xs font-bold text-slate-900 dark:text-slate-100">
                      Session &amp; Permissions
                    </div>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Roles are enforced server-side via JWT authentication.
                    </p>
                  </div>
                  {currentUser ? (
                    <button
                      type="button"
                      onClick={() => {
                        onClose();
                        onLogout();
                      }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border border-rose-500/30 bg-rose-500/10 text-rose-600 dark:text-rose-300 hover:bg-rose-500/15 transition cursor-pointer"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Logout
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        onClose();
                        onOpenLogin();
                      }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white transition cursor-pointer"
                    >
                      <LogIn className="h-3.5 w-3.5" />
                      Sign In
                    </button>
                  )}
                </div>

                {accountError && (
                  <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 flex items-center gap-2 text-xs text-rose-700 dark:text-rose-300">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    {accountError}
                  </div>
                )}

                <div className="grid sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">
                      Full Name
                    </label>
                    <input
                      type="text"
                      value={draftAccount.fullName}
                      disabled={!currentUser}
                      onChange={(e) =>
                        setDraftAccount({ ...draftAccount, fullName: e.target.value })
                      }
                      className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-65"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">
                      Work Email
                    </label>
                    <input
                      type="email"
                      value={draftAccount.email}
                      disabled
                      className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm focus:outline-none opacity-65"
                    />
                  </div>
                </div>

                <div className="grid sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">
                      Assigned Role (managed by system)
                    </label>
                    <input
                      type="text"
                      readOnly
                      value={userRole === 'admin' ? 'Admin' : 'Reviewer'}
                      className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-slate-900/70 text-sm text-slate-500 dark:text-slate-400 cursor-not-allowed"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">
                      Organization
                    </label>
                    <input
                      type="text"
                      value={draftAccount.organization}
                      disabled={!currentUser}
                      onChange={(e) =>
                        setDraftAccount({
                          ...draftAccount,
                          organization: e.target.value,
                        })
                      }
                      className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-65"
                    />
                  </div>
                </div>

                <div className="pt-2 flex justify-end">
                  <button
                    type="submit"
                    disabled={!currentUser || savingAccount}
                    className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-md shadow-indigo-500/20 transition cursor-pointer disabled:opacity-60"
                  >
                    {savingAccount ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Check className="h-3.5 w-3.5" />
                    )}
                    {savingAccount ? 'Saving...' : 'Save Account Details'}
                  </button>
                </div>
              </form>
            )}

            {tab === 'usage' && (
              <div className="space-y-5">
                {!currentUser ? (
                  <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-xs text-slate-400">
                    Sign in to view live usage metrics.
                  </div>
                ) : usageLoading ? (
                  <div className="py-12 text-center text-xs text-slate-500">
                    <Loader2 className="h-5 w-5 animate-spin inline-block mr-2 text-indigo-500" />
                    Loading usage from backend...
                  </div>
                ) : usageError ? (
                  <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 flex items-center gap-2 text-xs text-rose-700 dark:text-rose-300">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    {usageError}
                  </div>
                ) : (
                  <>
                    <div className="p-4 rounded-2xl border border-indigo-500/30 bg-indigo-500/[0.06] flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="text-xs font-semibold text-indigo-600 dark:text-indigo-300">
                          Current Plan
                        </div>
                        <div className="text-lg font-bold mt-0.5">
                          {usageData?.plan || account.plan || 'Workspace'}
                        </div>
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          Live metrics reported by GET /api/usage
                        </p>
                      </div>
                      <span className="text-xs font-mono font-semibold text-emerald-500">
                        {usageData?.status || 'Active'}
                      </span>
                    </div>

                    <div className="space-y-4">
                      {(usageData?.metrics || []).map((m, idx) => {
                        const pct =
                          m.limit > 0
                            ? Math.min(100, Math.round((m.used / m.limit) * 100))
                            : 0;
                        return (
                          <div
                            key={m.id || m.label}
                            className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/50 space-y-2"
                          >
                            <div className="flex items-center justify-between text-xs">
                              <span className="font-semibold text-slate-800 dark:text-slate-200">
                                {m.label}
                              </span>
                              <span className="font-mono text-slate-600 dark:text-slate-300 tabular-nums">
                                {m.used.toLocaleString()} / {m.limit.toLocaleString()} {m.unit} ({pct}%)
                              </span>
                            </div>
                            <div className="h-2 rounded-sm bg-slate-200 dark:bg-slate-800 overflow-hidden">
                              <div
                                className={`h-full ${BAR_COLORS[idx % BAR_COLORS.length]} transition-all duration-500`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </>
                )}
              </div>
            )}

            {tab === 'backend' && (
              <div className="space-y-5">
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Server className="h-4 w-4 text-indigo-500" />
                      <h3 className="text-sm font-bold">Backend API Route</h3>
                    </div>
                    <span className="text-[11px] font-mono text-slate-400">
                      FastAPI + MySQL
                    </span>
                  </div>

                  <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                    Point this to your FastAPI backend or use the{' '}
                    <code className="font-mono text-indigo-500">/api</code> Vite proxy. Keep database credentials and Gemini API keys strictly in backend environment variables.
                  </p>

                  <div className="flex flex-wrap gap-2">
                    <input
                      type="text"
                      value={apiBaseInput}
                      onChange={(e) => setApiBaseInput(e.target.value)}
                      placeholder="/api or http://localhost:8000/api"
                      className="flex-1 min-w-[200px] px-3.5 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                    <button
                      type="button"
                      onClick={handleSaveEndpoint}
                      className="px-3.5 py-2 rounded-xl text-xs font-semibold border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
                    >
                      Save Path
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleTestConnection()}
                      disabled={testingConn}
                      className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white cursor-pointer disabled:opacity-60"
                    >
                      {testingConn ? 'Testing...' : 'Test Connection'}
                    </button>
                  </div>

                  {connResult && (
                    <div
                      className={`p-3 rounded-xl text-xs border ${
                        connResult.connected
                          ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                          : 'border-amber-500/30 bg-amber-500/10 text-amber-800 dark:text-amber-300'
                      }`}
                    >
                      {connResult.message}
                    </div>
                  )}
                </div>

                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold">
                      Server Environment Variables (.env)
                    </span>
                    <button
                      type="button"
                      onClick={() => void handleCopyEnv()}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-500 hover:underline cursor-pointer"
                    >
                      {copiedEnv ? (
                        <>
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" /> Copy .env Template
                        </>
                      )}
                    </button>
                  </div>

                  <pre className="p-3 rounded-xl bg-slate-900 text-slate-200 font-mono text-[11px] overflow-x-auto leading-relaxed">
                    {envTemplate}
                  </pre>

                  <div className="text-[11px] text-slate-500 dark:text-slate-400 space-y-1">
                    <div className="font-semibold text-slate-700 dark:text-slate-300">
                      Connected API Endpoints:
                    </div>
                    <div className="font-mono grid sm:grid-cols-2 gap-1">
                      <span>POST {endpoints.authLogin}</span>
                      <span>POST {endpoints.authRegister}</span>
                      <span>GET {endpoints.authMe}</span>
                      <span>GET {endpoints.account}</span>
                      <span>GET {endpoints.usage}</span>
                      <span>GET {endpoints.dashboardSummary}</span>
                      <span>GET {endpoints.rules}</span>
                      <span>GET {endpoints.rulesSearch}</span>
                      <span>POST {endpoints.proposalsDraft}</span>
                      <span>POST {endpoints.evaluateProposal}</span>
                      <span>POST {endpoints.rewriteClause}</span>
                      <span>GET {endpoints.evaluations}</span>
                      <span>GET {endpoints.auditLogs}</span>
                      <span>GET {endpoints.studioAgents}</span>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
