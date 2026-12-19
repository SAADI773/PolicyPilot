import { useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Award,
  Bot,
  Check,
  CheckCircle2,
  ChevronRight,
  Copy,
  Database,
  Download,
  FileText,
  GitBranch,
  HelpCircle,
  History,
  Loader2,
  Network,
  Pencil,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  XCircle,
} from 'lucide-react';
import {
  AgentMessage,
  DecisionHistoryItem,
  EvaluationMeta,
  ProposalClause,
  ProposalDocument,
  ReasoningStep,
  ViolationItem,
} from '../types/compliance';
import { buildFinalDocumentText } from '../services/apiClient';
import { ComplianceGauge } from './MetricsPrimitives';

interface AgentGraphViewProps {
  activeNodeId: string;
  selectedNodeId: string;
  onSelectNode: (nodeId: string) => void;
}

function AgentGraphView({
  activeNodeId,
  selectedNodeId,
  onSelectNode,
}: AgentGraphViewProps) {
  const nodes = [
    {
      id: 'ingest',
      label: 'Read Document',
      sub: 'Splits Into Lines',
      x: 70,
      y: 130,
      icon: FileText,
      stats: { latency: '110ms', tokens: '1,420', status: 'Done' },
    },
    {
      id: 'worker',
      label: 'Worker Agent',
      sub: 'Drafts & Rewrites',
      x: 270,
      y: 60,
      icon: Bot,
      stats: { latency: '640ms', tokens: '3,810', status: 'Active' },
    },
    {
      id: 'rag',
      label: 'Rule Lookup',
      sub: 'Finds Matching Rules',
      x: 270,
      y: 210,
      icon: Database,
      stats: { latency: '185ms', tokens: '2,190', status: 'Done' },
    },
    {
      id: 'policy',
      label: 'Audit Agent',
      sub: 'Flags Violations',
      x: 490,
      y: 130,
      icon: ShieldAlert,
      stats: { latency: '520ms', tokens: '4,105', status: 'Checking' },
    },
    {
      id: 'revise',
      label: 'Fix Suggestions',
      sub: 'Writes Safer Lines',
      x: 490,
      y: 265,
      icon: RefreshCw,
      stats: { latency: '410ms', tokens: '2,640', status: 'Ready' },
    },
    {
      id: 'approve',
      label: 'Your Approval',
      sub: 'Accept / Edit / Reject',
      x: 690,
      y: 130,
      icon: Award,
      stats: { latency: '45ms', tokens: '512', status: 'Waiting' },
    },
  ];

  const edges = [
    { from: 'ingest', to: 'worker' },
    { from: 'ingest', to: 'rag' },
    { from: 'worker', to: 'policy' },
    { from: 'rag', to: 'policy' },
    { from: 'policy', to: 'revise', dashed: true },
    { from: 'revise', to: 'worker', dashed: true },
    { from: 'policy', to: 'approve' },
  ];

  const getNode = (id: string) => nodes.find((n) => n.id === id);
  const inspected = getNode(selectedNodeId || activeNodeId || 'policy');

  return (
    <div className="flex flex-col h-full justify-between space-y-4">
      <div className="relative rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-950/95 overflow-hidden p-4 min-h-[340px]">
        <div
          className="absolute inset-0 opacity-20"
          style={{
            backgroundImage: 'radial-gradient(#6366F1 1px, transparent 1px)',
            backgroundSize: '20px 20px',
          }}
        />

        <div className="relative z-10 flex items-center justify-between text-xs text-slate-400 mb-2">
          <span className="font-mono flex items-center gap-1.5">
            <Network className="h-3.5 w-3.5 text-indigo-400" />
            HOW YOUR DOCUMENT IS CHECKED
          </span>
          <span className="text-emerald-400 font-mono">Active</span>
        </div>

        <svg viewBox="0 0 840 330" className="w-full h-[270px] select-none">
          <defs>
            <marker
              id="arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#6366F1" />
            </marker>
          </defs>

          {edges.map((e, i) => {
            const a = getNode(e.from);
            const b = getNode(e.to);
            if (!a || !b) return null;
            const x1 = a.x + 70;
            const y1 = a.y + 24;
            const x2 = b.x - 6;
            const y2 = b.y + 24;
            const isFlowing = activeNodeId === e.from || activeNodeId === e.to;
            return (
              <g key={i}>
                <path
                  d={`M ${x1} ${y1} C ${(x1 + x2) / 2} ${y1}, ${(x1 + x2) / 2} ${y2}, ${x2} ${y2}`}
                  fill="none"
                  stroke={isFlowing ? '#818CF8' : '#334155'}
                  strokeWidth={isFlowing ? 2.5 : 1.5}
                  strokeDasharray={e.dashed ? '5,5' : 'none'}
                  markerEnd="url(#arrow)"
                />
                {isFlowing && (
                  <circle r="4" fill="#10B981">
                    <animateMotion
                      dur="1.4s"
                      repeatCount="indefinite"
                      path={`M ${x1} ${y1} C ${(x1 + x2) / 2} ${y1}, ${(x1 + x2) / 2} ${y2}, ${x2} ${y2}`}
                    />
                  </circle>
                )}
              </g>
            );
          })}

          {nodes.map((node) => {
            const isActive = activeNodeId === node.id;
            const isSelected = inspected?.id === node.id;
            return (
              <g
                key={node.id}
                transform={`translate(${node.x}, ${node.y})`}
                onClick={() => onSelectNode(node.id)}
                className="cursor-pointer"
              >
                {isActive && (
                  <rect
                    x="-5"
                    y="-5"
                    width="150"
                    height="58"
                    rx="14"
                    fill="none"
                    stroke="#6366F1"
                    strokeWidth="2"
                    opacity="0.75"
                  >
                    <animate
                      attributeName="opacity"
                      values="0.9;0.25;0.9"
                      dur="1.5s"
                      repeatCount="indefinite"
                    />
                  </rect>
                )}
                <rect
                  width="140"
                  height="48"
                  rx="11"
                  fill={isSelected ? '#1E1B4B' : '#0F172A'}
                  stroke={isActive ? '#818CF8' : isSelected ? '#6366F1' : '#334155'}
                  strokeWidth={isActive || isSelected ? 2 : 1.2}
                />
                <text
                  x="14"
                  y="21"
                  fill="#F8FAFC"
                  fontSize="11.5"
                  fontWeight="700"
                  fontFamily="Plus Jakarta Sans, sans-serif"
                >
                  {node.label}
                </text>
                <text
                  x="14"
                  y="36"
                  fill="#94A3B8"
                  fontSize="9.5"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {node.sub}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {inspected && (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/70 p-4">
          <div className="flex items-center justify-between mb-2">
            <div>
              <span className="text-xs font-mono text-indigo-500">Node Inspector</span>
              <h4 className="font-bold text-sm">
                {inspected.label} — {inspected.sub}
              </h4>
            </div>
            <span className="text-xs font-mono text-indigo-500 dark:text-indigo-400">
              {inspected.stats.status}
            </span>
          </div>
          <div className="grid grid-cols-3 gap-3 pt-2 text-xs tabular-nums">
            <div className="p-2.5 rounded-lg bg-white dark:bg-slate-950 border border-slate-200/70 dark:border-slate-800">
              <div className="text-slate-400">Latency</div>
              <div className="font-mono font-bold mt-0.5">{inspected.stats.latency}</div>
            </div>
            <div className="p-2.5 rounded-lg bg-white dark:bg-slate-950 border border-slate-200/70 dark:border-slate-800">
              <div className="text-slate-400">Context Tokens</div>
              <div className="font-mono font-bold mt-0.5">{inspected.stats.tokens}</div>
            </div>
            <div className="p-2.5 rounded-lg bg-white dark:bg-slate-950 border border-slate-200/70 dark:border-slate-800">
              <div className="text-slate-400">Determinism</div>
              <div className="font-mono font-bold text-emerald-500 mt-0.5">Temp 0.0</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

interface LiveWorkspaceScreenProps {
  doc: ProposalDocument | null;
  evalMeta?: EvaluationMeta | null;
  decisionHistory?: DecisionHistoryItem[];
  violations: Record<string, ViolationItem>;
  messages: AgentMessage[];
  reasoningSteps: ReasoningStep[];
  complianceScore: number | null;
  loading?: boolean;
  reevaluating?: boolean;
  activeClauseId: string;
  setActiveClauseId: (id: string) => void;
  onOpenViolation: (violationId: string) => void;
  onAcceptFix: (violationId: string) => Promise<void> | void;
  onEditFix: (violationId: string, editedText: string) => Promise<void> | void;
  onRejectFix: (violationId: string, note?: string) => Promise<void> | void;
  onRevertFix: (violationId: string) => Promise<void> | void;
  onAcceptAllFixes: () => Promise<void> | void;
  onReevaluate?: () => Promise<void>;
  onStartNewProposal?: () => void;
  activeGraphNode: string;
  onOpenExportModal: () => void;
}

export function LiveWorkspaceScreen({
  doc,
  evalMeta = null,
  decisionHistory = [],
  violations,
  messages,
  reasoningSteps,
  complianceScore,
  loading = false,
  reevaluating = false,
  activeClauseId,
  setActiveClauseId,
  onOpenViolation,
  onAcceptFix,
  onEditFix,
  onRejectFix,
  onRevertFix,
  onAcceptAllFixes,
  onReevaluate,
  onStartNewProposal,
  activeGraphNode,
  onOpenExportModal,
}: LiveWorkspaceScreenProps) {
  const [rightTab, setRightTab] = useState<'conversation' | 'reasoning' | 'history' | 'graph'>(
    'conversation'
  );
  const [docViewMode, setDocViewMode] = useState<'annotated' | 'diff' | 'final'>(
    'annotated'
  );
  const [hoveredClause, setHoveredClause] = useState<string | null>(null);
  const [expandedWhyStep, setExpandedWhyStep] = useState<string | null>(null);
  const [selectedGraphNode, setSelectedGraphNode] = useState('policy');
  const [chatInput, setChatInput] = useState('');
  const [localMessages, setLocalMessages] = useState<AgentMessage[]>([]);
  const [inlineEditingId, setInlineEditingId] = useState<string | null>(null);
  const [inlineEditDraft, setInlineEditDraft] = useState('');
  const [copiedFinal, setCopiedFinal] = useState(false);

  const stepRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const allMessages = useMemo(
    () => [...messages, ...localMessages],
    [messages, localMessages]
  );

  const openViolationsCount = useMemo(
    () => Object.values(violations).filter((v) => v.status === 'open').length,
    [violations]
  );
  const flaggedTotal = Object.keys(violations).length;
  const reviewedCount = flaggedTotal - openViolationsCount;
  const reviewProgress = flaggedTotal === 0 ? 100 : Math.round((reviewedCount / flaggedTotal) * 100);
  const hasAcceptedOrEdited = useMemo(
    () =>
      Object.values(violations).some(
        (v) => v.status === 'accepted' || v.status === 'edited'
      ),
    [violations]
  );

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-slate-500 dark:text-slate-400 gap-3">
        <Loader2 className="h-6 w-6 animate-spin text-indigo-500" />
        <p className="text-sm">Loading evaluation workspace...</p>
      </div>
    );
  }

  if (!doc) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900/60 p-12 text-center space-y-3">
        <ShieldCheck className="h-8 w-8 text-indigo-500 mx-auto" />
        <h2 className="text-lg font-bold">No evaluation selected yet</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400 max-w-md mx-auto">
          Draft or upload a proposal to run a real backend compliance evaluation and inspect flagged clauses here.
        </p>
        {onStartNewProposal && (
          <button
            type="button"
            onClick={onStartNewProposal}
            className="mt-2 inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold bg-indigo-600 hover:bg-indigo-500 text-white cursor-pointer"
          >
            New Compliance Review
          </button>
        )}
      </div>
    );
  }

  const handleClauseClick = (clause: ProposalClause) => {
    setActiveClauseId(clause.id);
    if (clause.violationId) {
      onOpenViolation(clause.violationId);
    }
    const el = stepRefs.current[clause.id];
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  const handleSendFollowup = (e: React.FormEvent) => {
    e.preventDefault();
    if (!chatInput.trim()) return;
    const q = chatInput.trim();
    setChatInput('');
    const userMsg: AgentMessage = {
      id: `u-${Date.now()}`,
      agent: 'user',
      name: 'You',
      role: 'Reviewer',
      timestamp: 'Now',
      content: q,
    };
    const replyMsg: AgentMessage = {
      id: `a-${Date.now() + 1}`,
      agent: 'policy',
      name: evalMeta?.modelName || 'PolicyPilot Assistant',
      role: 'Review Status',
      timestamp: 'Now',
      content:
        evalMeta?.status === 'failed'
          ? `This evaluation failed: ${evalMeta.errorMessage || 'LLM request failed.'}`
          : openViolationsCount === 0
          ? `All ${flaggedTotal} flagged issue(s) have been reviewed. Current result: ${evalMeta?.result || 'completed'}.`
          : `There are ${openViolationsCount} open issue(s) awaiting decision out of ${flaggedTotal} total. Click Accept, Edit, or Reject on any clause card to persist your decision.`,
      citation: evalMeta?.result ? `Result: ${evalMeta.result}` : 'Active Evaluation',
      whySummary: 'Summarized from the active backend evaluation state.',
    };
    setLocalMessages((prev) => [...prev, userMsg, replyMsg]);
  };

  const handleCopyFinal = async () => {
    const finalText = buildFinalDocumentText(doc, violations);
    try {
      await navigator.clipboard.writeText(finalText);
      setCopiedFinal(true);
      setTimeout(() => setCopiedFinal(false), 2000);
    } catch {
      setCopiedFinal(false);
    }
  };

  const statusBadge = (() => {
    if (evalMeta?.status === 'failed') {
      return {
        label: 'Evaluation Failed',
        className: 'text-rose-600 dark:text-rose-400',
        icon: XCircle,
      };
    }
    if (evalMeta?.result === 'out_of_scope') {
      return {
        label: 'Out of Scope',
        className: 'text-slate-500 dark:text-slate-400',
        icon: AlertTriangle,
      };
    }
    if (evalMeta?.result === 'needs_review') {
      return {
        label: 'Needs Review',
        className: 'text-amber-600 dark:text-amber-400',
        icon: AlertTriangle,
      };
    }
    if (openViolationsCount > 0) {
      return {
        label: `${openViolationsCount} Issue${openViolationsCount > 1 ? 's' : ''} Flagged`,
        className: 'text-rose-600 dark:text-rose-400',
        icon: ShieldAlert,
      };
    }
    if (evalMeta?.result === 'non_compliant') {
      return {
        label: 'Non-Compliant',
        className: 'text-rose-600 dark:text-rose-400',
        icon: ShieldAlert,
      };
    }
    return {
      label: evalMeta?.reviewComplete ? 'Review Complete · Compliant' : 'Compliant',
      className: 'text-emerald-600 dark:text-emerald-400',
      icon: ShieldCheck,
    };
  })();
  const StatusIcon = statusBadge.icon;

  return (
    <div className="space-y-5">
      {evalMeta?.status === 'failed' && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 flex items-start gap-3 text-xs sm:text-sm text-rose-700 dark:text-rose-200"
        >
          <XCircle className="h-5 w-5 shrink-0 mt-0.5 text-rose-500" />
          <div>
            <div className="font-bold">Evaluation Failed</div>
            <p className="mt-0.5">
              {evalMeta.errorMessage || 'The configured AI model call failed and no fallback score was generated.'}
            </p>
          </div>
        </div>
      )}

      {evalMeta?.result === 'out_of_scope' && evalMeta.status !== 'failed' && (
        <div className="rounded-2xl border border-slate-300 dark:border-slate-700 bg-slate-100/80 dark:bg-slate-800/40 p-4 flex items-start gap-3 text-xs sm:text-sm text-slate-700 dark:text-slate-200">
          <AlertTriangle className="h-5 w-5 shrink-0 mt-0.5 text-amber-500" />
          <div>
            <div className="font-bold">Out of Scope</div>
            <p className="mt-0.5">
              {evalMeta.summary || 'No active policy evidence matched this proposal, so no compliance score was assigned.'}
            </p>
          </div>
        </div>
      )}

      {/* Workspace Top Bar */}
      <div className="relative overflow-hidden rounded-2xl border border-slate-200/80 dark:border-white/[0.07] bg-white dark:bg-slate-900/70 backdrop-blur-xl p-4 sm:p-5 flex flex-wrap items-center justify-between gap-4 shadow-sm">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-indigo-500/60 to-transparent" />
        <div className="flex items-center gap-4 min-w-0">
          <ComplianceGauge score={complianceScore} size={62} />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-lg sm:text-xl font-bold tracking-tight truncate">
                {doc.title}
              </h1>
              <span className={`inline-flex items-center gap-1.5 text-xs font-semibold whitespace-nowrap ${statusBadge.className}`}>
                <StatusIcon className="h-3.5 w-3.5 shrink-0" />
                {statusBadge.label}
              </span>
              {evalMeta?.modelName && (
                <span className="font-mono text-[10px] px-2 py-0.5 rounded-full border border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400">
                  {evalMeta.modelName}
                </span>
              )}
            </div>
            <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-0.5 truncate">
              <span className="font-mono">{doc.id}</span> · {doc.counterparty} ·{' '}
              {doc.regulations.join(' · ')}
              {evalMeta?.originalScore !== null &&
                evalMeta?.originalScore !== undefined &&
                complianceScore !== null &&
                evalMeta.originalScore !== complianceScore && (
                  <span className="ml-2 font-mono text-emerald-500">
                    ({Math.round(evalMeta.originalScore)} → {Math.round(complianceScore)})
                  </span>
                )}
            </p>
            {flaggedTotal > 0 && (
              <div className="mt-2.5 flex items-center gap-2.5 max-w-sm">
                <div className="h-1.5 flex-1 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-indigo-500 via-violet-500 to-emerald-500 transition-all duration-500"
                    style={{ width: `${reviewProgress}%` }}
                  />
                </div>
                <span className="shrink-0 font-mono text-[10px] sm:text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                  {reviewedCount}/{flaggedTotal} reviewed
                </span>
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          {openViolationsCount > 0 && (
            <button
              type="button"
              onClick={() => void onAcceptAllFixes()}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs sm:text-sm font-semibold bg-emerald-600 hover:bg-emerald-500 text-white shadow-lg shadow-emerald-500/20 transition whitespace-nowrap cursor-pointer"
            >
              <CheckCircle2 className="h-4 w-4" />
              Accept All Fixes ({openViolationsCount})
            </button>
          )}

          {onReevaluate &&
            evalMeta?.status === 'completed' &&
            hasAcceptedOrEdited && (
              <button
                type="button"
                disabled={reevaluating}
                onClick={() => void onReevaluate()}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs sm:text-sm font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-lg shadow-indigo-500/20 transition whitespace-nowrap cursor-pointer disabled:opacity-60"
              >
                {reevaluating ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <RefreshCw className="h-4 w-4" />
                )}
                {reevaluating ? 'Re-evaluating...' : 'Re-evaluate Revised Proposal'}
              </button>
            )}

          <button
            type="button"
            onClick={onOpenExportModal}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs sm:text-sm font-semibold border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition whitespace-nowrap cursor-pointer"
          >
            <Download className="h-4 w-4" />
            Download Report
          </button>
        </div>
      </div>

      {/* Split Screen Layout */}
      <div className="grid lg:grid-cols-12 gap-6 items-start">
        {/* LEFT PANE: Interactive Document Viewer */}
        <div className="lg:col-span-7 rounded-2xl border border-slate-200/80 dark:border-white/[0.07] bg-white dark:bg-slate-900/70 backdrop-blur-xl shadow-sm overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3 bg-slate-50/80 dark:bg-slate-950/50">
            <div className="flex items-center gap-2 text-xs font-mono text-slate-500 dark:text-slate-400">
              <FileText className="h-4 w-4 text-indigo-400 shrink-0" />
              <span>DOCUMENT CLAUSES (ORIGINAL SAFE UNTIL YOU APPROVE)</span>
            </div>

            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1 p-1 rounded-lg bg-slate-200/70 dark:bg-slate-900">
                {(
                  [
                    { id: 'annotated', label: 'Annotated' },
                    { id: 'diff', label: 'Diff' },
                    { id: 'final', label: 'Final Doc' },
                  ] as const
                ).map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setDocViewMode(m.id)}
                    className={`px-2.5 py-1 rounded-md text-xs font-semibold transition whitespace-nowrap cursor-pointer ${
                      docViewMode === m.id
                        ? 'bg-white dark:bg-indigo-600 text-slate-900 dark:text-white shadow-xs'
                        : 'text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={handleCopyFinal}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap cursor-pointer"
              >
                {copiedFinal ? (
                  <Check className="h-3.5 w-3.5 text-emerald-500" />
                ) : (
                  <Copy className="h-3.5 w-3.5" />
                )}
                {copiedFinal ? 'Copied' : 'Copy'}
              </button>
            </div>
          </div>

          {docViewMode === 'final' ? (
            <div className="p-6 max-h-[720px] overflow-y-auto space-y-4">
              {openViolationsCount > 0 && (
                <div className="p-3 rounded-xl border border-amber-500/30 bg-amber-500/10 text-xs text-amber-800 dark:text-amber-300">
                  {openViolationsCount} flagged clause(s) are still unreviewed. Original text is preserved until you Accept or Edit.
                </div>
              )}
              <pre className="whitespace-pre-wrap font-sans text-sm leading-7 text-slate-800 dark:text-slate-200">
                {buildFinalDocumentText(doc, violations)}
              </pre>
            </div>
          ) : (
            <div className="p-6 space-y-5 max-h-[720px] overflow-y-auto">
              {doc.clauses.map((clause) => {
                const viol = clause.violationId
                  ? violations[clause.violationId]
                  : null;
                const isEdited = viol?.status === 'edited';
                const isAccepted = viol?.status === 'accepted';
                const isRejected = viol?.status === 'rejected';
                const effectiveStatus = isAccepted || isEdited
                  ? 'resolved'
                  : isRejected
                  ? 'rejected'
                  : clause.status;

                const isSelected = activeClauseId === clause.id;
                const isInlineEditing =
                  viol && inlineEditingId === viol.id;

                const borderClass =
                  effectiveStatus === 'violation'
                    ? 'border-rose-500/50 bg-rose-500/[0.04] hover:bg-rose-500/[0.08]'
                    : effectiveStatus === 'warning'
                    ? 'border-amber-500/50 bg-amber-500/[0.04] hover:bg-amber-500/[0.08]'
                    : effectiveStatus === 'resolved'
                    ? 'border-emerald-500/50 bg-emerald-500/[0.05]'
                    : effectiveStatus === 'rejected'
                    ? 'border-slate-300 dark:border-slate-700 bg-slate-100/60 dark:bg-slate-800/40'
                    : 'border-slate-200/80 dark:border-slate-800/80 hover:border-slate-300 dark:hover:border-slate-700';

                const underlineClass =
                  effectiveStatus === 'violation'
                    ? 'underline decoration-rose-500 decoration-wavy decoration-2 underline-offset-4'
                    : effectiveStatus === 'warning'
                    ? 'underline decoration-amber-500 decoration-2 underline-offset-4'
                    : '';

                const displayedText =
                  isEdited && viol?.editedText
                    ? viol.editedText
                    : isAccepted && clause.fixedText
                    ? clause.fixedText
                    : clause.text;

                return (
                  <div
                    key={clause.id}
                    role="group"
                    tabIndex={0}
                    aria-label={`${clause.section}. ${viol ? `${viol.regulation}. Press Enter to review the suggested fix.` : 'Verified compliant.'}`}
                    onClick={() => handleClauseClick(clause)}
                    onKeyDown={(e) => {
                      if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) {
                        e.preventDefault();
                        handleClauseClick(clause);
                      }
                    }}
                    onMouseEnter={() => setHoveredClause(clause.id)}
                    onMouseLeave={() => setHoveredClause(null)}
                    className={`relative rounded-xl border p-4 transition-all cursor-pointer ${borderClass} ${
                      isSelected ? 'ring-2 ring-indigo-500' : ''
                    }`}
                  >
                    {hoveredClause === clause.id && viol && viol.status === 'open' && (
                      <div className="hidden sm:flex absolute -top-9 right-3 z-20 px-3 py-1 rounded-lg bg-slate-900 text-white text-xs font-medium shadow-xl border border-slate-700 items-center gap-1.5 pointer-events-none">
                        <AlertTriangle className="h-3.5 w-3.5 text-rose-400" />
                        {viol.regulation} · Click to review or edit fix
                      </div>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                        {clause.section}
                      </h3>

                      {effectiveStatus === 'violation' && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-600 dark:text-rose-400">
                          <XCircle className="h-3.5 w-3.5" /> {viol?.regulation}
                        </span>
                      )}
                      {effectiveStatus === 'warning' && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-amber-600 dark:text-amber-400">
                          <AlertTriangle className="h-3.5 w-3.5" /> {viol?.regulation}
                        </span>
                      )}
                      {effectiveStatus === 'resolved' && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-600 dark:text-emerald-400">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          {isEdited ? 'Approved Custom Edit' : 'Remediated by AI Redline'}
                        </span>
                      )}
                      {effectiveStatus === 'rejected' && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500">
                          Rejected · Original Kept
                        </span>
                      )}
                      {effectiveStatus === 'compliant' && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
                          <Check className="h-3.5 w-3.5" /> Verified Compliant
                        </span>
                      )}
                    </div>

                    {docViewMode === 'diff' && (isAccepted || isEdited) ? (
                      <div className="space-y-1.5">
                        <p className="text-xs sm:text-sm leading-relaxed text-rose-600 dark:text-rose-400 line-through">
                          {clause.originalText || clause.text}
                        </p>
                        <p className="text-sm sm:text-[15px] leading-relaxed text-emerald-700 dark:text-emerald-300 font-medium">
                          {displayedText}
                        </p>
                      </div>
                    ) : (
                      <p
                        className={`text-sm sm:text-[15px] leading-relaxed text-slate-700 dark:text-slate-300 ${underlineClass}`}
                      >
                        {displayedText}
                      </p>
                    )}

                    {/* Inline Reasoning + Accept / Edit / Reject Controls for Violating Clauses */}
                    {viol && (
                      <div
                        className="mt-3 pt-3 border-t border-slate-200/60 dark:border-slate-800/60 space-y-2.5"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                          <span className="font-semibold text-slate-800 dark:text-slate-200">
                            Why it violates:{' '}
                          </span>
                          {viol.explanation}
                        </div>

                        {clause.suggestedFixes && clause.suggestedFixes.length > 1 && (
                          <div className="rounded-lg border border-indigo-500/20 bg-indigo-500/[0.04] p-2.5 text-xs space-y-1.5">
                            <div className="font-semibold text-indigo-600 dark:text-indigo-300">
                              All Clause Fixes ({clause.suggestedFixes.length})
                            </div>
                            {clause.suggestedFixes.map((fix, fixIdx) => (
                              <div key={fixIdx} className="text-slate-600 dark:text-slate-300 leading-relaxed">
                                <span className="font-mono text-[10px] text-indigo-500 mr-1.5">
                                  #{fixIdx + 1}
                                </span>
                                {fix}
                              </div>
                            ))}
                          </div>
                        )}

                        {clause.violationIds && clause.violationIds.length > 1 && (
                          <div className="flex flex-wrap gap-1.5">
                            {clause.violationIds.map((vid) => {
                              const rv = violations[vid];
                              if (!rv) return null;
                              return (
                                <button
                                  key={vid}
                                  type="button"
                                  onClick={() => onOpenViolation(vid)}
                                  className={`px-2 py-1 rounded-md text-[10px] font-mono font-semibold border cursor-pointer ${
                                    rv.status === 'accepted' || rv.status === 'edited'
                                      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300'
                                      : rv.status === 'rejected'
                                      ? 'border-slate-400/40 bg-slate-500/10 text-slate-500'
                                      : 'border-rose-500/40 bg-rose-500/10 text-rose-600 dark:text-rose-300'
                                  }`}
                                >
                                  {rv.regulation} · {rv.status}
                                </button>
                              );
                            })}
                          </div>
                        )}

                        {viol.status === 'open' && clause.fixedText && !isInlineEditing && !(clause.suggestedFixes && clause.suggestedFixes.length > 1) && (
                          <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/[0.05] p-2.5 text-xs text-slate-700 dark:text-slate-200">
                            <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                              Suggested Correction:{' '}
                            </span>
                            {clause.fixedText}
                          </div>
                        )}

                        {isInlineEditing && viol ? (
                          <div className="space-y-2">
                            <textarea
                              rows={3}
                              value={inlineEditDraft}
                              onChange={(e) => setInlineEditDraft(e.target.value)}
                              className="w-full p-2.5 rounded-lg text-xs border border-indigo-500/50 bg-white dark:bg-slate-950 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                            />
                            <div className="flex items-center justify-end gap-2">
                              <button
                                type="button"
                                onClick={() => setInlineEditingId(null)}
                                className="px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 dark:border-slate-700 cursor-pointer"
                              >
                                Cancel
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  if (inlineEditDraft.trim()) {
                                    onEditFix(viol.id, inlineEditDraft.trim());
                                    setInlineEditingId(null);
                                  }
                                }}
                                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 text-white cursor-pointer"
                              >
                                Save & Apply Edit
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                onClick={() => onAcceptFix(viol.id)}
                                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition whitespace-nowrap cursor-pointer ${
                                  viol.status === 'accepted'
                                    ? 'bg-emerald-600 text-white'
                                    : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/25'
                                }`}
                              >
                                <Check className="h-3.5 w-3.5" />
                                Accept
                              </button>

                              <button
                                type="button"
                                onClick={() => {
                                  setInlineEditingId(viol.id);
                                  setInlineEditDraft(
                                    viol.editedText ||
                                      clause.fixedText ||
                                      clause.text
                                  );
                                }}
                                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition whitespace-nowrap cursor-pointer ${
                                  viol.status === 'edited'
                                    ? 'bg-indigo-600 border-indigo-600 text-white'
                                    : 'border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800'
                                }`}
                              >
                                <Pencil className="h-3.5 w-3.5" />
                                Edit
                              </button>

                              <button
                                type="button"
                                onClick={() => onRejectFix(viol.id)}
                                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition whitespace-nowrap cursor-pointer ${
                                  viol.status === 'rejected'
                                    ? 'bg-slate-800 border-slate-700 text-white'
                                    : 'border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800'
                                }`}
                              >
                                Reject
                              </button>

                              {viol.status !== 'open' && (
                                <button
                                  type="button"
                                  onClick={() => onRevertFix(viol.id)}
                                  className="inline-flex items-center gap-1 px-2 py-1 text-xs text-slate-500 hover:text-slate-900 dark:hover:text-white cursor-pointer"
                                >
                                  <RotateCcw className="h-3 w-3" />
                                  Revert
                                </button>
                              )}
                            </div>

                            <button
                              type="button"
                              onClick={() => onOpenViolation(viol.id)}
                              className="text-indigo-500 hover:underline text-xs font-semibold inline-flex items-center gap-1 whitespace-nowrap cursor-pointer"
                            >
                              Full Diff <ChevronRight className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* RIGHT PANE: Tabbed Multi-Agent Panel */}
        <div className="lg:col-span-5 rounded-2xl border border-slate-200/80 dark:border-white/[0.07] bg-white dark:bg-slate-900/70 backdrop-blur-xl shadow-sm flex flex-col h-[560px] sm:h-[640px] lg:h-[775px] lg:sticky lg:top-24">
          <div role="tablist" aria-label="Agent panel tabs" className="p-2 border-b border-slate-200 dark:border-slate-800 grid grid-cols-4 gap-1 bg-slate-50/80 dark:bg-slate-950/50 rounded-t-2xl">
            <button
              type="button"
              role="tab"
              aria-selected={rightTab === 'conversation'}
              onClick={() => setRightTab('conversation')}
              className={`py-2 px-2 rounded-xl text-[11px] font-semibold flex items-center justify-center gap-1 transition cursor-pointer whitespace-nowrap ${
                rightTab === 'conversation'
                  ? 'bg-indigo-600 text-white shadow-md shadow-indigo-500/20'
                  : 'text-slate-600 dark:text-slate-400 hover:bg-slate-200/60 dark:hover:bg-slate-800'
              }`}
            >
              <Bot className="h-3.5 w-3.5" />
              Chat
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={rightTab === 'reasoning'}
              onClick={() => setRightTab('reasoning')}
              className={`py-2 px-2 rounded-xl text-[11px] font-semibold flex items-center justify-center gap-1 transition cursor-pointer whitespace-nowrap ${
                rightTab === 'reasoning'
                  ? 'bg-indigo-600 text-white shadow-md shadow-indigo-500/20'
                  : 'text-slate-600 dark:text-slate-400 hover:bg-slate-200/60 dark:hover:bg-slate-800'
              }`}
            >
              <GitBranch className="h-3.5 w-3.5" />
              Reasons ({reasoningSteps.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={rightTab === 'history'}
              onClick={() => setRightTab('history')}
              className={`py-2 px-2 rounded-xl text-[11px] font-semibold flex items-center justify-center gap-1 transition cursor-pointer whitespace-nowrap ${
                rightTab === 'history'
                  ? 'bg-indigo-600 text-white shadow-md shadow-indigo-500/20'
                  : 'text-slate-600 dark:text-slate-400 hover:bg-slate-200/60 dark:hover:bg-slate-800'
              }`}
            >
              <History className="h-3.5 w-3.5" />
              History ({decisionHistory.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={rightTab === 'graph'}
              onClick={() => setRightTab('graph')}
              className={`py-2 px-2 rounded-xl text-[11px] font-semibold flex items-center justify-center gap-1 transition cursor-pointer whitespace-nowrap ${
                rightTab === 'graph'
                  ? 'bg-indigo-600 text-white shadow-md shadow-indigo-500/20'
                  : 'text-slate-600 dark:text-slate-400 hover:bg-slate-200/60 dark:hover:bg-slate-800'
              }`}
            >
              <Network className="h-3.5 w-3.5" />
              Flow
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-4">
            {rightTab === 'conversation' && (
              <div className="space-y-4">
                {allMessages.map((m) => {
                  const isWorker = m.agent === 'worker';
                  const isUser = m.agent === 'user';
                  return (
                    <div
                      key={m.id}
                      className={`rounded-xl p-3.5 border ${
                        isWorker
                          ? 'border-indigo-500/25 bg-indigo-500/[0.04]'
                          : isUser
                          ? 'border-slate-300 dark:border-slate-700 bg-slate-100/70 dark:bg-slate-800/60'
                          : 'border-emerald-500/25 bg-emerald-500/[0.04]'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1.5">
                        <div className="flex items-center gap-2">
                          <div
                            className={`h-6 w-6 rounded-lg flex items-center justify-center text-white ${
                              isWorker
                                ? 'bg-indigo-600'
                                : isUser
                                ? 'bg-slate-600'
                                : 'bg-emerald-600'
                            }`}
                          >
                            {isWorker ? (
                              <Bot className="h-3.5 w-3.5" />
                            ) : isUser ? (
                              <Terminal className="h-3.5 w-3.5" />
                            ) : (
                              <ShieldCheck className="h-3.5 w-3.5" />
                            )}
                          </div>
                          <div>
                            <span className="text-xs font-bold">{m.name}</span>
                            <span className="text-[11px] text-slate-400 ml-1.5">
                              {m.role}
                            </span>
                          </div>
                        </div>
                        <span className="text-[10px] font-mono text-slate-400 tabular-nums">
                          {m.timestamp}
                        </span>
                      </div>

                      <p className="text-xs sm:text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                        {m.content}
                      </p>

                      {(m.citation || m.whySummary) && (
                        <div className="mt-2.5 pt-2 border-t border-slate-200/50 dark:border-slate-800/60 flex flex-wrap items-center justify-between gap-2">
                          {m.citation && (
                            <span className="text-[11px] font-mono text-slate-600 dark:text-slate-300">
                              {m.citation}
                            </span>
                          )}
                          {m.whySummary && (
                            <button
                              type="button"
                              onClick={() =>
                                m.violationId
                                  ? onOpenViolation(m.violationId)
                                  : setRightTab('reasoning')
                              }
                              className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-500 hover:text-indigo-400 cursor-pointer"
                            >
                              <HelpCircle className="h-3 w-3" /> Why?
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {rightTab === 'reasoning' && (
              <div className="space-y-3">
                {reasoningSteps.map((step) => {
                  const viol = step.violationId ? violations[step.violationId] : null;
                  const resolved =
                    viol?.status === 'accepted' || viol?.status === 'edited';
                  const verdict = resolved ? 'compliant' : step.verdict;
                  const isExpanded = expandedWhyStep === step.id;

                  return (
                    <div
                      key={step.id}
                      ref={(el) => {
                        stepRefs.current[step.clauseId] = el;
                      }}
                      className={`rounded-xl border p-3.5 transition-all ${
                        activeClauseId === step.clauseId
                          ? 'border-indigo-500 bg-indigo-500/5'
                          : 'border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/40'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1.5">
                        <span className="text-xs font-mono font-bold text-slate-500 dark:text-slate-400 tabular-nums">
                          Step 0{step.stepNumber} · {step.section}
                        </span>
                        <span
                          className={`text-[11px] font-bold uppercase ${
                            verdict === 'violation'
                              ? 'text-rose-500'
                              : verdict === 'warning'
                              ? 'text-amber-500'
                              : verdict === 'info'
                              ? 'text-slate-400'
                              : 'text-emerald-500'
                          }`}
                        >
                          {resolved ? 'Fixed · Compliant' : verdict}
                        </span>
                      </div>

                      <div className="text-xs font-mono text-indigo-500 dark:text-indigo-400 mb-1">
                        RAG Citation: {step.retrievedDoc}
                      </div>

                      <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                        {step.summary}
                      </p>

                      <div className="mt-2.5 flex items-center justify-between text-[11px] text-slate-400 tabular-nums">
                        <span>
                          Confidence:{' '}
                          <strong className="text-slate-700 dark:text-slate-200">
                            {step.confidence !== null && step.confidence !== undefined
                              ? `${step.confidence}%`
                              : '—'}
                          </strong>{' '}
                          · {step.latency}
                        </span>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedWhyStep(isExpanded ? null : step.id)
                            }
                            className="text-indigo-500 hover:underline font-semibold flex items-center gap-1 cursor-pointer"
                          >
                            <HelpCircle className="h-3 w-3" />{' '}
                            {isExpanded ? 'Hide Source' : 'Why?'}
                          </button>
                          {viol && viol.status === 'open' && (
                            <button
                              type="button"
                              onClick={() => onOpenViolation(viol.id)}
                              className="px-2 py-0.5 rounded bg-indigo-600 text-white font-semibold cursor-pointer"
                            >
                              Fix
                            </button>
                          )}
                        </div>
                      </div>

                      {isExpanded && (
                        <div className="mt-2.5 p-2.5 rounded-lg bg-slate-900 text-slate-200 text-xs font-mono border border-slate-700">
                          <div className="text-[10px] text-indigo-400 mb-1">
                            RETRIEVED REGULATORY PASSAGE:
                          </div>
                          “{step.ragPassage}”
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {rightTab === 'history' && (
              <div className="space-y-3">
                {decisionHistory.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-6 text-center text-xs text-slate-400">
                    No reviewer decisions recorded yet. Accept, Edit, Reject, or Reopen a violation to build the audit trail.
                  </div>
                ) : (
                  decisionHistory.map((item) => (
                    <div
                      key={item.id}
                      className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/40 p-3 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-bold uppercase text-indigo-500">
                          {item.action}
                        </span>
                        <span className="text-[10px] font-mono text-slate-400 tabular-nums">
                          {new Date(item.createdAt).toLocaleString()}
                        </span>
                      </div>
                      <div className="text-slate-700 dark:text-slate-200">
                        <span className="font-mono text-slate-400">{item.previousStatus || 'open'}</span>
                        {' → '}
                        <span className="font-semibold">{item.newStatus}</span>
                        {item.scoreAfter !== null && item.scoreAfter !== undefined && (
                          <span className="ml-2 font-mono text-emerald-500">
                            (Score: {item.scoreAfter}%)
                          </span>
                        )}
                      </div>
                      {(item.reviewerName || item.reviewerEmail) && (
                        <div className="text-[11px] text-slate-500">
                          By: {item.reviewerName || item.reviewerEmail}
                        </div>
                      )}
                      {item.decisionNote && (
                        <div className="text-[11px] italic text-slate-500 dark:text-slate-400">
                          “{item.decisionNote}”
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            )}

            {rightTab === 'graph' && (
              <AgentGraphView
                activeNodeId={activeGraphNode}
                selectedNodeId={selectedGraphNode}
                onSelectNode={setSelectedGraphNode}
              />
            )}
          </div>

          {rightTab === 'conversation' && (
            <form
              onSubmit={handleSendFollowup}
              className="p-3 border-t border-slate-200 dark:border-slate-800 flex items-center gap-2"
            >
              <input
                type="text"
                aria-label="Ask the policy agent a follow-up question"
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                placeholder="Ask Policy Agent about GDPR, SOC 2, or redlines..."
                className="flex-1 px-3 py-2 rounded-xl text-xs bg-slate-100 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <button
                type="submit"
                className="p-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white transition cursor-pointer"
                aria-label="Send message"
              >
                <Send className="h-3.5 w-3.5" />
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
