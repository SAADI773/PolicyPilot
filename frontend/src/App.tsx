import { useCallback, useEffect, useRef, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  History,
  Layers,
  LayoutDashboard,
  LogIn,
  LogOut,
  Moon,
  PlusCircle,
  Search,
  Settings,
  Shield,
  ShieldCheck,
  Sun,
  UserCheck,
  X,
} from 'lucide-react';
import {
  acceptAllEvaluationFixes,
  createRule,
  draftProposalFromPrompt,
  evaluateProposalById,
  evaluateProposalInline,
  fetchEvaluationDecisions,
  fetchEvaluationDetail,
  fetchEvaluations,
  fetchRules,
  MappedWorkspaceEvaluation,
  reevaluateEvaluation,
  rewriteClauseApi,
  setUnauthorizedHandler,
  submitViolationDecision,
  toggleRuleStatus,
  updateAccount,
  uploadProposalFile,
} from './services/apiClient';
import {
  AccountProfile,
  DEFAULT_ACCOUNT_PROFILE,
} from './services/backendConfig';
import {
  clearSession,
  getCurrentSession,
  logout as authLogout,
  restoreSession,
  subscribeSession,
  updateSessionProfile,
} from './services/authService';
import {
  AgentMessage,
  AppScreen,
  AuthSession,
  DecisionHistoryItem,
  EvaluationMeta,
  ProposalDocument,
  ReasoningStep,
  RegulationItem,
  StudioRule,
  UserRole,
  ViolationItem,
} from './types/compliance';
import { LandingScreen } from './components/LandingScreen';
import { LoginScreen } from './components/LoginScreen';
import { RegisterScreen } from './components/RegisterScreen';
import { PolicyPilotLogo } from './components/PolicyPilotLogo';
import { ComplianceStudioScreen } from './components/ComplianceStudioScreen';
import { LiveWorkspaceScreen } from './components/LiveWorkspaceScreen';
import { ViolationDetailDrawer } from './components/ViolationDetailDrawer';
import { DashboardScreen } from './components/DashboardScreen';
import { NewProposalScreen } from './components/NewProposalScreen';
import { KnowledgeBaseScreen } from './components/KnowledgeBaseScreen';
import { AuditLogScreen } from './components/AuditLogScreen';
import { ExportReportModal } from './components/ExportReportModal';
import { CommandPalette } from './components/CommandPalette';
import { SettingsModal } from './components/SettingsModal';

const THEME_STORAGE_KEY = 'policypilot_theme';
const PROTECTED_SCREENS = new Set<AppScreen>([
  'studio',
  'workspace',
  'dashboard',
  'new',
  'knowledge',
  'audit',
]);

export default function App() {
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === 'dark' || saved === 'light') return saved === 'dark';
    } catch {
      // ignore storage errors
    }
    return true;
  });
  const [screen, setScreen] = useState<AppScreen>('landing');
  const [regulations, setRegulations] = useState<RegulationItem[]>([]);
  const [rulesLoading, setRulesLoading] = useState(false);
  const [rulesError, setRulesError] = useState<string | null>(null);

  const [evalMeta, setEvalMeta] = useState<EvaluationMeta | null>(null);
  const [doc, setDoc] = useState<ProposalDocument | null>(null);
  const [violations, setViolations] = useState<Record<string, ViolationItem>>({});
  const [messages, setMessages] = useState<AgentMessage[]>([]);
  const [reasoningSteps, setReasoningSteps] = useState<ReasoningStep[]>([]);
  const [decisionHistory, setDecisionHistory] = useState<DecisionHistoryItem[]>([]);
  const [workspaceLoading, setWorkspaceLoading] = useState(false);
  const [reevaluating, setReevaluating] = useState(false);

  const [activeClauseId, setActiveClauseId] = useState('');
  const [drawerViolationId, setDrawerViolationId] = useState<string | null>(null);
  const [exportReportData, setExportReportData] = useState<{
    id: string;
    evaluationId?: string;
    title: string;
    score: number | null;
    status?: string;
    hash?: string;
  } | null>(null);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [session, setSession] = useState<AuthSession | null>(() =>
    getCurrentSession()
  );
  const [account, setAccount] = useState<AccountProfile>(DEFAULT_ACCOUNT_PROFILE);
  const [toast, setToast] = useState<string | null>(null);
  const [activeGraphNode, setActiveGraphNode] = useState('policy');
  const toastTimerRef = useRef<number | null>(null);

  const currentUser = session?.user ?? null;
  const currentRole: UserRole = currentUser?.role ?? 'reviewer';

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => setToast(null), 4000);
  }, []);

  const applyEvaluation = useCallback((mapped: MappedWorkspaceEvaluation) => {
    setEvalMeta(mapped.meta);
    setDoc(mapped.doc);
    setViolations(mapped.violations);
    setMessages(mapped.messages);
    setReasoningSteps(mapped.reasoningSteps);
    setDecisionHistory(mapped.decisionHistory);
    setActiveClauseId(mapped.doc.clauses[0]?.id ?? '');
    setActiveGraphNode(
      mapped.meta.status === 'failed'
        ? 'policy'
        : Object.keys(mapped.violations).length > 0
        ? 'policy'
        : 'approve'
    );
  }, []);

  const clearWorkspaceState = useCallback(() => {
    setRegulations([]);
    setRulesError(null);
    setEvalMeta(null);
    setDoc(null);
    setViolations({});
    setMessages([]);
    setReasoningSteps([]);
    setDecisionHistory([]);
    setActiveClauseId('');
    setDrawerViolationId(null);
    setExportReportData(null);
  }, []);

  const navigate = useCallback(
    (next: AppScreen) => {
      if (PROTECTED_SCREENS.has(next) && !getCurrentSession()) {
        setScreen('login');
        showToast('Please sign in to access your workspace');
        return;
      }
      setScreen(next);
    },
    [showToast]
  );

  // Restore session & register global 401 handler
  useEffect(() => {
    const unsubscribe = subscribeSession((nextSession) => {
      setSession(nextSession);
    });

    setUnauthorizedHandler(() => {
      clearSession();
      clearWorkspaceState();
      setScreen('login');
      showToast('Session expired — please sign in again');
    });

    void restoreSession().then((restored) => {
      setSession(restored);
    });

    return () => {
      unsubscribe();
      setUnauthorizedHandler(null);
    };
  }, [clearWorkspaceState, showToast]);

  useEffect(() => {
    if (!currentUser) {
      setAccount(DEFAULT_ACCOUNT_PROFILE);
      return;
    }
    setAccount({
      fullName: currentUser.fullName,
      email: currentUser.email,
      role: currentUser.role === 'admin' ? 'Admin' : 'Reviewer',
      organization: currentUser.organization,
      plan: currentUser.plan,
    });
  }, [currentUser]);

  const loadRules = useCallback(async () => {
    if (!getCurrentSession()) return;
    setRulesLoading(true);
    setRulesError(null);
    try {
      const items = await fetchRules(true);
      setRegulations(items);
    } catch (err) {
      setRulesError(
        err instanceof Error ? err.message : 'Unable to load rules from backend.'
      );
    } finally {
      setRulesLoading(false);
    }
  }, []);

  const loadLatestEvaluation = useCallback(async () => {
    if (!getCurrentSession()) return;
    setWorkspaceLoading(true);
    try {
      const list = await fetchEvaluations();
      if (list.length > 0) {
        const latest = await fetchEvaluationDetail(list[0].id);
        applyEvaluation(latest);
      } else {
        setEvalMeta(null);
        setDoc(null);
        setViolations({});
        setMessages([]);
        setReasoningSteps([]);
        setDecisionHistory([]);
      }
    } catch {
      // keep empty state cleanly
    } finally {
      setWorkspaceLoading(false);
    }
  }, [applyEvaluation]);

  useEffect(() => {
    if (!currentUser) return;
    void loadRules();
    void loadLatestEvaluation();
  }, [currentUser?.id, loadRules, loadLatestEvaluation]);

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle('dark', darkMode);
    root.style.colorScheme = darkMode ? 'dark' : 'light';
    try {
      localStorage.setItem(THEME_STORAGE_KEY, darkMode ? 'dark' : 'light');
    } catch {
      // ignore storage errors
    }
  }, [darkMode]);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  const complianceScore = evalMeta?.complianceScore ?? null;

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen((prev) => !prev);
      } else if ((e.metaKey || e.ctrlKey) && e.key === ',') {
        e.preventDefault();
        setSettingsOpen((prev) => !prev);
      } else if (e.key === 'Escape') {
        setCmdOpen(false);
        setSettingsOpen(false);
        setDrawerViolationId(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const handleOpenEvaluation = useCallback(
    async (evaluationId: string) => {
      setWorkspaceLoading(true);
      setScreen('workspace');
      try {
        const mapped = await fetchEvaluationDetail(evaluationId);
        applyEvaluation(mapped);
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : 'Unable to load evaluation.'
        );
      } finally {
        setWorkspaceLoading(false);
      }
    },
    [applyEvaluation, showToast]
  );

  const applyDecisionResult = useCallback(
    async (
      status: 'accepted' | 'edited' | 'rejected' | 'reopen',
      violationId: string,
      options?: { editedText?: string; decisionNote?: string }
    ) => {
      try {
        const res = await submitViolationDecision(violationId, {
          status,
          editedText: options?.editedText,
          decisionNote: options?.decisionNote,
        });
        setViolations((prev) => ({
          ...prev,
          [violationId]: res.violation,
        }));
        setEvalMeta((prev) =>
          prev
            ? {
                ...prev,
                complianceScore: res.complianceScore,
                originalScore: res.originalScore,
                result: res.result,
                originalResult: res.originalResult,
                reviewComplete: res.reviewComplete,
                reviewedAt: res.reviewedAt,
              }
            : prev
        );
        if (res.evaluationId) {
          const history = await fetchEvaluationDecisions(res.evaluationId);
          setDecisionHistory(history);
        }
        setDrawerViolationId(null);
        setActiveGraphNode(status === 'accepted' || status === 'edited' ? 'approve' : 'policy');
        const label =
          status === 'accepted'
            ? 'Fix accepted — Compliance score recalculated'
            : status === 'edited'
            ? 'Custom edit saved — Compliance score recalculated'
            : status === 'rejected'
            ? 'Suggestion rejected — Original clause preserved'
            : 'Violation reopened for review';
        showToast(label);
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : 'Unable to save reviewer decision.'
        );
      }
    },
    [showToast]
  );

  const handleAcceptFix = useCallback(
    (violationId: string) => applyDecisionResult('accepted', violationId),
    [applyDecisionResult]
  );

  const handleEditFix = useCallback(
    (violationId: string, editedText: string, note?: string) =>
      applyDecisionResult('edited', violationId, { editedText, decisionNote: note }),
    [applyDecisionResult]
  );

  const handleRejectFix = useCallback(
    (violationId: string, note?: string) =>
      applyDecisionResult('rejected', violationId, { decisionNote: note }),
    [applyDecisionResult]
  );

  const handleRevertFix = useCallback(
    (violationId: string) => applyDecisionResult('reopen', violationId),
    [applyDecisionResult]
  );

  const handleAcceptAllFixes = useCallback(async () => {
    if (!evalMeta?.id) return;
    try {
      const updated = await acceptAllEvaluationFixes(evalMeta.id);
      applyEvaluation(updated);
      showToast('All pending AI fixes accepted');
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : 'Unable to accept all fixes.'
      );
    }
  }, [applyEvaluation, evalMeta?.id, showToast]);

  const handleReevaluate = useCallback(async () => {
    if (!evalMeta?.id) return;
    setReevaluating(true);
    try {
      const { httpStatus, evaluation } = await reevaluateEvaluation(evalMeta.id);
      applyEvaluation(evaluation);
      if (httpStatus === 502 || evaluation.meta.status === 'failed') {
        showToast(
          evaluation.meta.errorMessage || 'Re-evaluation failed on LLM provider.'
        );
      } else {
        const scoreLabel =
          evaluation.meta.complianceScore !== null
            ? `${Math.round(evaluation.meta.complianceScore)}%`
            : evaluation.meta.result || 'complete';
        showToast(`Re-evaluated revised proposal — ${scoreLabel}`);
      }
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : 'Unable to re-evaluate proposal.'
      );
    } finally {
      setReevaluating(false);
    }
  }, [applyEvaluation, evalMeta?.id, showToast]);

  const handleRewriteClause = useCallback(
    async (payload: {
      clauseText: string;
      violationId?: string;
      ruleCitation?: string;
      rationale?: string;
      suggestedTemplate?: string;
    }) => {
      return rewriteClauseApi(payload);
    },
    []
  );

  const handleEvaluationOutcome = useCallback(
    (httpStatus: number, evaluation: MappedWorkspaceEvaluation) => {
      applyEvaluation(evaluation);
      setScreen('workspace');
      if (httpStatus === 502 || evaluation.meta.status === 'failed') {
        showToast(
          evaluation.meta.errorMessage ||
            'Evaluation failed — no fallback score was generated'
        );
        return;
      }
      const count = Object.keys(evaluation.violations).length;
      if (evaluation.meta.result === 'out_of_scope') {
        showToast(`Evaluated "${evaluation.doc.title}" — Out of scope`);
      } else if (count > 0) {
        showToast(
          `Evaluated "${evaluation.doc.title}" — ${count} violation(s) flagged`
        );
      } else {
        showToast(`Evaluated "${evaluation.doc.title}" — Compliant`);
      }
    },
    [applyEvaluation, showToast]
  );

  const handleAnalyzeCustomDocument = useCallback(
    async (payload: { title: string; counterparty: string; rawText: string }) => {
      const { httpStatus, evaluation } = await evaluateProposalInline(payload);
      handleEvaluationOutcome(httpStatus, evaluation);
    },
    [handleEvaluationOutcome]
  );

  const handleUploadProposalFile = useCallback(
    async (file: File, title?: string) => {
      const uploaded = await uploadProposalFile(file, title);
      const { httpStatus, evaluation } = await evaluateProposalById(uploaded.id);
      handleEvaluationOutcome(httpStatus, evaluation);
    },
    [handleEvaluationOutcome]
  );

  const handleDraftWithAI = useCallback(
    async (prompt: string) => {
      const drafted = await draftProposalFromPrompt(prompt, true);
      if (drafted.proposalId) {
        const { httpStatus, evaluation } = await evaluateProposalById(
          drafted.proposalId
        );
        handleEvaluationOutcome(httpStatus, evaluation);
      } else {
        const { httpStatus, evaluation } = await evaluateProposalInline({
          title: drafted.title,
          counterparty: drafted.counterparty,
          rawText: drafted.rawText,
        });
        handleEvaluationOutcome(httpStatus, evaluation);
      }
    },
    [handleEvaluationOutcome]
  );

  const handleSendStudioToWorkspace = useCallback(
    async (payload: { title: string; content: string; rules: StudioRule[] }) => {
      try {
        await handleAnalyzeCustomDocument({
          title: payload.title,
          counterparty: '3-Step Studio',
          rawText: payload.content,
        });
      } catch (err) {
        showToast(
          err instanceof Error
            ? err.message
            : 'Unable to open proposal in Agent Workspace.'
        );
      }
    },
    [handleAnalyzeCustomDocument, showToast]
  );

  const handleAddRegulation = useCallback(
    async (payload: {
      code?: string;
      title: string;
      category: string;
      ruleText: string;
      keywords: string[];
      compliantTemplate?: string;
      rationale?: string;
      tags?: string[];
    }) => {
      if (currentRole !== 'admin') {
        throw new Error('Admin role required to add Knowledge Base rules.');
      }
      const created = await createRule(payload);
      setRegulations((prev) => [created, ...prev]);
      showToast(`Activated rule "${created.code}" in Knowledge Base`);
    },
    [currentRole, showToast]
  );

  const handleToggleRegulationStatus = useCallback(
    async (regId: string) => {
      if (currentRole !== 'admin') {
        showToast('Admin role required to toggle Knowledge Base rules');
        return;
      }
      try {
        const updated = await toggleRuleStatus(regId);
        setRegulations((prev) => prev.map((r) => (r.id === regId ? updated : r)));
        showToast(`Rule "${updated.code}" is now ${updated.status}`);
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : 'Unable to toggle rule status.'
        );
      }
    },
    [currentRole, showToast]
  );

  const handleAuthSuccess = useCallback(
    (nextSession: AuthSession, mode: 'login' | 'register') => {
      setSession(nextSession);
      setScreen('dashboard');
      showToast(
        mode === 'register'
          ? `Account created as ${nextSession.user.role} — Welcome, ${nextSession.user.fullName}`
          : `Signed in as ${nextSession.user.fullName} (${nextSession.user.role})`
      );
    },
    [showToast]
  );

  const handleLogout = useCallback(async () => {
    await authLogout();
    setSession(null);
    clearWorkspaceState();
    setScreen('landing');
    showToast('Signed out successfully');
  }, [clearWorkspaceState, showToast]);

  const handleSaveAccount = useCallback(async (next: AccountProfile) => {
    const saved = await updateAccount({
      fullName: next.fullName,
      organization: next.organization,
      plan: next.plan,
    });
    setAccount(saved);
    if (getCurrentSession()) {
      updateSessionProfile({
        fullName: saved.fullName,
        organization: saved.organization,
      });
    }
  }, []);

  if (screen === 'landing') {
    return (
      <LandingScreen
        onEnterStudio={() => navigate('studio')}
        onEnterWorkspace={() => navigate('workspace')}
        onOpenLogin={() => setScreen('login')}
        onOpenRegister={() => setScreen('register')}
        onOpenDashboard={() => navigate('dashboard')}
        currentUser={currentUser}
        darkMode={darkMode}
        setDarkMode={setDarkMode}
      />
    );
  }

  if (screen === 'login') {
    return (
      <LoginScreen
        darkMode={darkMode}
        setDarkMode={setDarkMode}
        onSuccess={(s) => handleAuthSuccess(s, 'login')}
        onGoToRegister={() => setScreen('register')}
        onBackHome={() => setScreen('landing')}
      />
    );
  }

  if (screen === 'register') {
    return (
      <RegisterScreen
        darkMode={darkMode}
        setDarkMode={setDarkMode}
        onSuccess={(s) => handleAuthSuccess(s, 'register')}
        onGoToLogin={() => setScreen('login')}
        onBackHome={() => setScreen('landing')}
      />
    );
  }

  const navItems: Array<{
    id: AppScreen;
    label: string;
    icon: typeof ShieldCheck;
  }> = [
    { id: 'studio', label: '3-Step Studio', icon: Layers },
    { id: 'workspace', label: 'Agent Workspace', icon: ShieldCheck },
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'new', label: 'New Proposal', icon: PlusCircle },
    { id: 'knowledge', label: 'Knowledge Base', icon: BookOpen },
    { id: 'audit', label: 'Audit Log', icon: History },
  ];

  const activeViolation = drawerViolationId
    ? violations[drawerViolationId] ?? null
    : null;
  const activeClauseForDrawer =
    activeViolation && doc
      ? doc.clauses.find(
          (c) =>
            c.id === activeViolation.clauseId ||
            c.violationId === activeViolation.id ||
            (c.violationIds && c.violationIds.includes(activeViolation.id))
        )
      : null;

  const openCommandPalette = () => setCmdOpen(true);
  const closeToast = () => {
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    setToast(null);
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-[#070B14] dark:text-slate-100 flex flex-col relative">
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div className="absolute -top-48 left-1/4 h-[420px] w-[620px] rounded-full bg-indigo-500/[0.06] blur-[130px]" />
        <div className="absolute top-1/3 -right-32 h-[360px] w-[360px] rounded-full bg-violet-500/[0.05] blur-[120px]" />
      </div>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[70] focus:rounded-xl focus:bg-indigo-600 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>

      {/* Top Navigation Shell */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 dark:border-white/[0.07] bg-white/80 dark:bg-[#070B14]/80 backdrop-blur-2xl">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
          <div className="flex items-center gap-5 min-w-0">
            <button
              type="button"
              onClick={() => setScreen('landing')}
              className="flex items-center gap-2.5 text-left cursor-pointer shrink-0 rounded-xl"
              aria-label="PolicyPilot home"
            >
              <div className="relative h-9 w-9 shrink-0 flex items-center justify-center">
                <PolicyPilotLogo className="h-9 w-9 drop-shadow-[0_5px_12px_rgba(37,99,235,0.35)]" />
              </div>
              <span className="flex flex-col leading-none">
                <span className="font-extrabold text-lg tracking-tight whitespace-nowrap">
                  <span className="text-black dark:text-white">Policy</span>
                  <span className="text-blue-600 dark:text-blue-400">Pilot</span>
                </span>
                <span className="mt-1 hidden lg:block font-mono text-[9px] uppercase tracking-[0.16em] text-slate-400 dark:text-slate-500">
                  Compliance OS
                </span>
              </span>
            </button>

            <nav aria-label="Main navigation" className="hidden xl:flex items-center gap-0.5">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active = screen === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => navigate(item.id)}
                    aria-current={active ? 'page' : undefined}
                    className={`px-2.5 2xl:px-3 py-2 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition whitespace-nowrap cursor-pointer ${
                      active
                        ? 'bg-indigo-600 text-white shadow-sm shadow-indigo-500/25'
                        : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/70 hover:text-slate-900 dark:hover:text-slate-100'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {item.label}
                  </button>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            <button
              type="button"
              onClick={openCommandPalette}
              aria-label="Open command menu"
              className="group inline-flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100/70 dark:bg-slate-900 px-2.5 sm:px-3 py-2 text-xs font-medium text-slate-500 dark:text-slate-400 hover:border-indigo-500/50 hover:text-slate-700 dark:hover:text-slate-200 transition cursor-pointer whitespace-nowrap"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden md:inline">Jump to...</span>
              <kbd className="hidden lg:inline-flex items-center rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                ⌘K
              </kbd>
            </button>

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              title="Open account settings"
              className={`hidden sm:inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-2 text-xs font-semibold capitalize transition cursor-pointer whitespace-nowrap ${
                currentRole === 'admin'
                  ? 'border-violet-500/35 bg-violet-500/10 text-violet-700 dark:text-violet-300 hover:bg-violet-500/15'
                  : 'border-emerald-500/35 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/15'
              }`}
            >
              {currentRole === 'admin' ? (
                <Shield className="h-3.5 w-3.5" />
              ) : (
                <UserCheck className="h-3.5 w-3.5" />
              )}
              <span>{currentRole}</span>
            </button>

            {currentUser ? (
              <button
                type="button"
                onClick={() => void handleLogout()}
                aria-label="Sign out"
                title={`Signed in as ${currentUser.email} — Click to sign out`}
                className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-800 bg-slate-100/70 dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:border-rose-500/50 hover:text-rose-600 dark:hover:text-rose-300 transition cursor-pointer whitespace-nowrap"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden md:inline">Logout</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setScreen('login')}
                aria-label="Sign in"
                className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-2 rounded-xl text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-sm shadow-indigo-500/20 transition cursor-pointer whitespace-nowrap"
              >
                <LogIn className="h-3.5 w-3.5" />
                <span className="hidden md:inline">Sign in</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              aria-label="Open settings"
              className="inline-flex items-center gap-2 px-2.5 sm:px-3 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-800 bg-slate-100/70 dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:border-indigo-500/50 transition cursor-pointer whitespace-nowrap"
            >
              <Settings className="h-3.5 w-3.5 text-indigo-500" />
              <span className="hidden lg:inline">Settings</span>
            </button>

            <button
              type="button"
              onClick={() => setDarkMode(!darkMode)}
              aria-label={darkMode ? 'Switch to light theme' : 'Switch to dark theme'}
              title={darkMode ? 'Switch to light theme' : 'Switch to dark theme'}
              className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
            >
              {darkMode ? (
                <Sun className="h-4 w-4 text-amber-400" />
              ) : (
                <Moon className="h-4 w-4 text-slate-700" />
              )}
            </button>
          </div>
        </div>

        {/* Compact Navigation for Medium & Small Screens */}
        <nav
          aria-label="Section navigation"
          className="xl:hidden flex overflow-x-auto px-4 py-2 gap-1.5 border-t border-slate-200 dark:border-slate-800 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
        >
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = screen === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => navigate(item.id)}
                aria-current={active ? 'page' : undefined}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold shrink-0 flex items-center gap-1.5 cursor-pointer transition ${
                  active
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}
        </nav>
      </header>

      {/* Toast Notification */}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-4 left-4 right-4 sm:left-auto sm:right-5 sm:bottom-5 z-[60] sm:max-w-md px-4 py-3 rounded-2xl bg-slate-900 dark:bg-indigo-600 text-white text-xs sm:text-sm font-semibold shadow-2xl border border-white/10 flex items-center gap-2.5 animate-toastIn"
        >
          <CheckCircle2 className="h-4 w-4 text-emerald-300 shrink-0" />
          <span className="flex-1 leading-snug">{toast}</span>
          <button
            type="button"
            onClick={closeToast}
            aria-label="Dismiss notification"
            className="p-1 rounded-lg text-white/70 hover:text-white hover:bg-white/10 cursor-pointer shrink-0"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Active Screen Viewport */}
      <main
        id="main-content"
        key={screen}
        className="relative z-10 flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-6 animate-screen-in"
      >
        {screen === 'studio' && (
          <ComplianceStudioScreen
            onSendToWorkspace={handleSendStudioToWorkspace}
            onShowToast={showToast}
          />
        )}

        {screen === 'workspace' && (
          <LiveWorkspaceScreen
            doc={doc}
            evalMeta={evalMeta}
            decisionHistory={decisionHistory}
            violations={violations}
            messages={messages}
            reasoningSteps={reasoningSteps}
            complianceScore={complianceScore}
            loading={workspaceLoading}
            reevaluating={reevaluating}
            activeClauseId={activeClauseId}
            setActiveClauseId={setActiveClauseId}
            onOpenViolation={(vId) => setDrawerViolationId(vId)}
            onAcceptFix={handleAcceptFix}
            onEditFix={handleEditFix}
            onRejectFix={handleRejectFix}
            onRevertFix={handleRevertFix}
            onAcceptAllFixes={handleAcceptAllFixes}
            onReevaluate={handleReevaluate}
            onStartNewProposal={() => navigate('new')}
            activeGraphNode={activeGraphNode}
            onOpenExportModal={() => {
              if (!doc) return;
              setExportReportData({
                id: doc.id,
                evaluationId: evalMeta?.id,
                title: doc.title,
                score: complianceScore,
                status: evalMeta?.result ?? undefined,
                hash: evalMeta?.verificationHash ?? undefined,
              });
            }}
          />
        )}

        {screen === 'dashboard' && (
          <DashboardScreen
            onOpenEvaluation={(id) => void handleOpenEvaluation(id)}
            onNavigate={navigate}
          />
        )}

        {screen === 'new' && (
          <NewProposalScreen
            regulations={regulations}
            onDraftWithAI={handleDraftWithAI}
            onAnalyzeCustomDocument={handleAnalyzeCustomDocument}
            onUploadProposalFile={handleUploadProposalFile}
          />
        )}

        {screen === 'knowledge' && (
          <KnowledgeBaseScreen
            regulations={regulations}
            loading={rulesLoading}
            error={rulesError}
            onRetryLoad={() => void loadRules()}
            userRole={currentRole}
            onAddRegulation={handleAddRegulation}
            onToggleRegulationStatus={handleToggleRegulationStatus}
            onOpenLogin={() => setScreen('login')}
          />
        )}

        {screen === 'audit' && (
          <AuditLogScreen
            onOpenReportModal={(row) => setExportReportData(row)}
            onOpenEvaluation={(id) => void handleOpenEvaluation(id)}
          />
        )}
      </main>

      {/* Violation Detail Slide-Over Drawer */}
      <ViolationDetailDrawer
        violation={activeViolation}
        clause={activeClauseForDrawer}
        onClose={() => setDrawerViolationId(null)}
        onAcceptFix={handleAcceptFix}
        onEditFix={handleEditFix}
        onRejectFix={handleRejectFix}
        onRevertFix={handleRevertFix}
        onRewriteClause={handleRewriteClause}
      />

      {/* Export Certificate Modal */}
      <ExportReportModal
        report={exportReportData}
        doc={doc}
        violations={violations}
        onClose={() => setExportReportData(null)}
      />

      {/* Cmd+K Command Palette */}
      <CommandPalette
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        onNavigate={navigate}
        onOpenSettings={() => setSettingsOpen(true)}
        onToggleTheme={() => setDarkMode((d) => !d)}
        isAuthenticated={Boolean(currentUser)}
        onLogout={() => void handleLogout()}
      />

      {/* Settings Modal */}
      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        account={account}
        currentUser={currentUser}
        userRole={currentRole}
        onSaveAccount={handleSaveAccount}
        onOpenLogin={() => setScreen('login')}
        onLogout={() => void handleLogout()}
        onShowToast={showToast}
      />
    </div>
  );
}
