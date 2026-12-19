import { useEffect, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  FileCheck2,
  Loader2,
  PlusCircle,
  RefreshCw,
  Search,
  ShieldCheck,
  Timer,
} from 'lucide-react';
import { fetchDashboardSummary } from '../services/apiClient';
import { AppScreen, DashboardSummaryData } from '../types/compliance';
import { AnimatedCounter, Sparkline } from './MetricsPrimitives';

interface DashboardScreenProps {
  onOpenEvaluation: (evaluationId: string) => void;
  onNavigate: (screen: AppScreen) => void;
}

export function DashboardScreen({
  onOpenEvaluation,
  onNavigate,
}: DashboardScreenProps) {
  const [data, setData] = useState<DashboardSummaryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [hoveredDonut, setHoveredDonut] = useState<number | null>(null);

  const loadSummary = async () => {
    setLoading(true);
    setError(null);
    try {
      const summary = await fetchDashboardSummary();
      setData(summary);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to load dashboard summary.'
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadSummary();
  }, []);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-slate-500 dark:text-slate-400 gap-3">
        <Loader2 className="h-6 w-6 animate-spin text-indigo-500" />
        <p className="text-sm">Loading compliance overview...</p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3 text-rose-700 dark:text-rose-300">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <h2 className="text-sm font-bold">Failed to load dashboard</h2>
            <p className="text-xs mt-1">{error || 'No summary returned.'}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void loadSummary()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-rose-600 text-white hover:bg-rose-500 transition cursor-pointer"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      </div>
    );
  }

  const trendPoints = data.trendData || [];
  const sparkScores =
    trendPoints.length >= 2
      ? trendPoints.map((d) => d.score)
      : [0, data.complianceRate];
  const sparkCounts =
    trendPoints.length >= 2
      ? trendPoints.map((d) => d.count)
      : [0, data.proposalsReviewed];

  const stats = [
    {
      label: 'Proposals Reviewed',
      value: data.proposalsReviewed,
      decimals: 0,
      badge: `${data.activeRulesCount} active rules`,
      spark: sparkCounts,
      color: '#6366F1',
      icon: FileCheck2,
      iconClass: 'bg-indigo-500/10 text-indigo-500',
    },
    {
      label: 'Compliance Rate',
      value: data.complianceRate,
      decimals: 1,
      suffix: '%',
      badge: 'Verified compliant',
      spark: sparkScores,
      color: '#10B981',
      icon: ShieldCheck,
      iconClass: 'bg-emerald-500/10 text-emerald-500',
    },
    {
      label: 'Violations Caught',
      value: data.violationsCaught,
      decimals: 0,
      badge: 'Pre-signature',
      spark: sparkCounts,
      color: '#F43F5E',
      icon: AlertTriangle,
      iconClass: 'bg-rose-500/10 text-rose-500',
    },
    {
      label: 'Avg. Review Time',
      value: data.avgReviewTimeSeconds,
      decimals: 1,
      suffix: 's',
      badge: 'Backend avg',
      spark: [data.avgReviewTimeSeconds || 0, data.avgReviewTimeSeconds || 0],
      color: '#F59E0B',
      icon: Timer,
      iconClass: 'bg-amber-500/10 text-amber-500',
    },
  ];

  const filteredProposals = data.recentProposals.filter(
    (p) =>
      p.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      p.category.toLowerCase().includes(searchQuery.toLowerCase()) ||
      p.status.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const breakdown = data.violationBreakdown || [];
  let cumulativePct = 0;
  const donutRadius = 54;
  const donutCirc = 2 * Math.PI * donutRadius;

  const minTrend = 0;
  const maxTrend = 100;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="font-mono text-[11px] font-bold uppercase tracking-[0.18em] text-indigo-600 dark:text-indigo-400">
            Overview
          </span>
          <h1 className="mt-1 text-2xl sm:text-3xl font-extrabold tracking-tight">
            Compliance Overview
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Live summary of reviewed documents, compliance scores, and rule checks.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadSummary()}
            className="inline-flex items-center gap-1.5 px-3 py-2.5 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => onNavigate('new')}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white shadow-lg shadow-indigo-500/25 transition cursor-pointer whitespace-nowrap"
          >
            <PlusCircle className="h-4 w-4" />
            New Compliance Review
          </button>
        </div>
      </div>

      {/* 4 Stat Cards */}
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {stats.map((s, idx) => {
          const Icon = s.icon;
          return (
            <div
              key={idx}
              className="group relative overflow-hidden rounded-2xl border border-slate-200/80 dark:border-white/[0.07] bg-white dark:bg-slate-900/70 backdrop-blur-xl p-5 shadow-sm hover:shadow-xl hover:shadow-indigo-500/5 hover:-translate-y-0.5 hover:border-indigo-500/30 transition-all duration-300"
            >
              <div
                className="pointer-events-none absolute -right-8 -top-8 h-28 w-28 rounded-full opacity-[0.08] blur-2xl transition-opacity group-hover:opacity-20"
                style={{ backgroundColor: s.color }}
              />
              <div className="relative flex items-center justify-between gap-2">
                <span
                  className={`flex h-9 w-9 items-center justify-center rounded-xl ${s.iconClass}`}
                >
                  <Icon className="h-4 w-4" />
                </span>
                <span className="inline-flex items-center gap-1 rounded-full bg-indigo-500/10 px-2 py-0.5 text-[10px] font-bold text-indigo-600 dark:text-indigo-300 whitespace-nowrap">
                  {s.badge}
                </span>
              </div>
              <div className="relative mt-4 text-xs font-medium text-slate-500 dark:text-slate-400">
                {s.label}
              </div>
              <div className="relative mt-1 flex items-end justify-between gap-2">
                <div className="text-2xl sm:text-3xl font-extrabold tracking-tight tabular-nums">
                  <AnimatedCounter
                    value={s.value}
                    decimals={s.decimals}
                    suffix={s.suffix || ''}
                  />
                </div>
                {s.spark.length >= 2 && <Sparkline data={s.spark} color={s.color} />}
              </div>
            </div>
          );
        })}
      </div>

      {/* Charts Row */}
      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 rounded-2xl border border-slate-200/80 dark:border-white/[0.07] bg-white dark:bg-slate-900/70 backdrop-blur-xl p-5 sm:p-6 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
            <div>
              <h2 className="font-bold text-base">Compliance Score Trend</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Average evaluation score from recorded backend reviews
              </p>
            </div>
            <span className="text-xs font-mono font-semibold text-indigo-500 tabular-nums">
              {trendPoints.length} point{trendPoints.length === 1 ? '' : 's'}
            </span>
          </div>

          {trendPoints.length === 0 ? (
            <div className="h-48 flex items-center justify-center text-xs text-slate-400 border border-dashed border-slate-200 dark:border-slate-800 rounded-xl">
              Run your first proposal evaluation to populate score trends.
            </div>
          ) : (
            <svg viewBox="0 0 560 190" className="w-full h-48 overflow-visible">
              <defs>
                <linearGradient id="trendGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#6366F1" stopOpacity="0.35" />
                  <stop offset="100%" stopColor="#6366F1" stopOpacity="0.0" />
                </linearGradient>
              </defs>

              {[0, 25, 50, 75, 100].map((tick) => {
                const y = 160 - ((tick - minTrend) / (maxTrend - minTrend)) * 140;
                return (
                  <g key={tick}>
                    <line
                      x1="35"
                      y1={y}
                      x2="545"
                      y2={y}
                      stroke="currentColor"
                      className="text-slate-200 dark:text-slate-800"
                      strokeDasharray="4,4"
                    />
                    <text
                      x="0"
                      y={y + 4}
                      fontSize="10"
                      fill="#94A3B8"
                      fontFamily="JetBrains Mono"
                    >
                      {tick}%
                    </text>
                  </g>
                );
              })}

              {(() => {
                const pts = trendPoints.map((d, i) => {
                  const denom = Math.max(1, trendPoints.length - 1);
                  const x =
                    trendPoints.length === 1
                      ? 290
                      : 45 + (i / denom) * 490;
                  const y =
                    160 -
                    ((Math.max(0, Math.min(100, d.score)) - minTrend) /
                      (maxTrend - minTrend)) *
                      140;
                  return { x, y, ...d };
                });
                const lineStr = pts.map((p) => `${p.x},${p.y}`).join(' ');
                const areaStr =
                  pts.length >= 2
                    ? `${pts[0].x},160 ${lineStr} ${pts[pts.length - 1].x},160`
                    : '';
                return (
                  <>
                    {areaStr && <polygon points={areaStr} fill="url(#trendGrad)" />}
                    {pts.length >= 2 && (
                      <polyline
                        fill="none"
                        stroke="#6366F1"
                        strokeWidth="3"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        points={lineStr}
                      />
                    )}
                    {pts.map((p, idx) => (
                      <g key={idx}>
                        <circle
                          cx={p.x}
                          cy={p.y}
                          r="4.5"
                          fill="#6366F1"
                          stroke="#fff"
                          strokeWidth="1.5"
                        />
                        <text
                          x={p.x}
                          y="182"
                          textAnchor="middle"
                          fontSize="10"
                          fill="#94A3B8"
                          fontFamily="JetBrains Mono"
                        >
                          {p.label}
                        </text>
                      </g>
                    ))}
                  </>
                );
              })()}
            </svg>
          )}
        </div>

        <div className="lg:col-span-5 rounded-2xl border border-slate-200/80 dark:border-white/[0.07] bg-white dark:bg-slate-900/70 backdrop-blur-xl p-5 sm:p-6 flex flex-col justify-between shadow-sm">
          <div>
            <h2 className="font-bold text-base">
              Violations Caught by Framework
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {data.violationsCaught} total violation
              {data.violationsCaught === 1 ? '' : 's'} intercepted pre-signature
            </p>
          </div>

          {breakdown.length === 0 ? (
            <div className="h-36 my-3 flex items-center justify-center text-xs text-slate-400 border border-dashed border-slate-200 dark:border-slate-800 rounded-xl">
              No violations recorded yet.
            </div>
          ) : (
            <div className="flex items-center justify-around gap-4 my-3">
              <div className="relative h-36 w-36 flex items-center justify-center">
                <svg viewBox="0 0 140 140" className="h-36 w-36 -rotate-90">
                  {breakdown.map((seg, idx) => {
                    const dash = (seg.pct / 100) * donutCirc;
                    const offset = -(cumulativePct / 100) * donutCirc;
                    cumulativePct += seg.pct;
                    return (
                      <circle
                        key={idx}
                        cx="70"
                        cy="70"
                        r={donutRadius}
                        fill="transparent"
                        stroke={seg.color}
                        strokeWidth={hoveredDonut === idx ? '16' : '13'}
                        strokeDasharray={`${dash} ${donutCirc}`}
                        strokeDashoffset={offset}
                        onMouseEnter={() => setHoveredDonut(idx)}
                        onMouseLeave={() => setHoveredDonut(null)}
                        className="transition-all cursor-pointer"
                      />
                    );
                  })}
                </svg>
                <div className="absolute text-center tabular-nums">
                  <div className="text-lg font-extrabold">
                    {hoveredDonut !== null
                      ? breakdown[hoveredDonut].count
                      : data.violationsCaught}
                  </div>
                  <div className="text-[10px] text-slate-400">
                    {hoveredDonut !== null
                      ? breakdown[hoveredDonut].label
                      : 'Total Caught'}
                  </div>
                </div>
              </div>

              <div className="space-y-2.5 flex-1">
                {breakdown.map((seg, idx) => (
                  <div
                    key={idx}
                    onMouseEnter={() => setHoveredDonut(idx)}
                    onMouseLeave={() => setHoveredDonut(null)}
                    className="flex items-center justify-between text-xs cursor-pointer"
                  >
                    <span className="flex items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 rounded-full shrink-0"
                        style={{ backgroundColor: seg.color }}
                      />
                      {seg.label}
                    </span>
                    <span className="font-mono font-semibold tabular-nums">
                      {seg.pct}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Recent Proposals + Recent Activity */}
      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 rounded-2xl border border-slate-200/80 dark:border-white/[0.07] bg-white dark:bg-slate-900/70 backdrop-blur-xl overflow-hidden shadow-sm">
          <div className="p-4 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-bold text-base">Recent Proposals</h2>
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter proposals..."
                className="pl-8 pr-3 py-1.5 rounded-xl text-xs bg-slate-100 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-[11px] font-mono uppercase text-slate-400">
                  <th className="py-3 px-4">Proposal</th>
                  <th className="py-3 px-4">Frameworks</th>
                  <th className="py-3 px-4">Score</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200/70 dark:divide-slate-800/70 text-sm">
                {filteredProposals.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-10 px-4 text-center">
                      <p className="text-sm font-semibold">
                        {data.recentProposals.length === 0
                          ? 'No evaluations recorded yet'
                          : 'No proposals match your filter'}
                      </p>
                      {data.recentProposals.length === 0 ? (
                        <button
                          type="button"
                          onClick={() => onNavigate('new')}
                          className="mt-2 text-xs font-semibold text-indigo-500 hover:underline cursor-pointer"
                        >
                          Start your first compliance review
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setSearchQuery('')}
                          className="mt-2 text-xs font-semibold text-indigo-500 hover:underline cursor-pointer"
                        >
                          Clear search
                        </button>
                      )}
                    </td>
                  </tr>
                )}
                {filteredProposals.map((p) => {
                  const hasScore =
                    typeof p.score === 'number' && Number.isFinite(p.score);
                  const statusColor =
                    p.status === 'Approved'
                      ? 'text-emerald-500'
                      : p.status === 'Non-Compliant' || p.status === 'Failed'
                      ? 'text-rose-500'
                      : p.status === 'Needs Review'
                      ? 'text-amber-500'
                      : 'text-slate-400';
                  return (
                    <tr
                      key={p.evaluationId || p.id}
                      onClick={() => {
                        if (p.evaluationId) onOpenEvaluation(p.evaluationId);
                      }}
                      className="hover:bg-slate-50 dark:hover:bg-slate-800/40 cursor-pointer transition"
                    >
                      <td className="py-3 px-4">
                        <div className="font-semibold text-slate-900 dark:text-slate-100">
                          {p.title}
                        </div>
                        <div className="text-xs text-slate-400 font-mono">
                          {p.id} · {p.category}
                        </div>
                      </td>
                      <td className="py-3 px-4 text-xs font-mono text-slate-600 dark:text-slate-300">
                        {p.frameworks.join(' · ') || '—'}
                      </td>
                      <td className="py-3 px-4 font-mono font-bold tabular-nums">
                        {hasScore ? (
                          <span
                            className={
                              p.score! >= 90
                                ? 'text-emerald-500'
                                : p.score! >= 70
                                ? 'text-amber-500'
                                : 'text-rose-500'
                            }
                          >
                            {Math.round(p.score!)}%
                          </span>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="py-3 px-4">
                        <span className={`text-xs font-semibold ${statusColor}`}>
                          {p.status}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <span className="text-xs font-semibold text-indigo-500 hover:underline">
                          Open →
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="lg:col-span-4 rounded-2xl border border-slate-200/80 dark:border-white/[0.07] bg-white dark:bg-slate-900/70 backdrop-blur-xl p-5 sm:p-6 space-y-4 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-base">Recent Evaluation Activity</h2>
            <span className="text-xs font-mono text-emerald-500">Live</span>
          </div>

          {data.recentProposals.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400 border border-dashed border-slate-200 dark:border-slate-800 rounded-xl">
              Activity will appear here as evaluations complete.
            </div>
          ) : (
            <div className="space-y-3.5">
              {data.recentProposals.slice(0, 5).map((ev) => (
                <div
                  key={ev.evaluationId || ev.id}
                  className="text-xs space-y-0.5 pb-3 border-b border-slate-100 dark:border-slate-800/70 last:border-0 last:pb-0"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-800 dark:text-slate-200 truncate">
                      {ev.title}
                    </span>
                    <span className="text-[10px] font-mono text-slate-400 tabular-nums shrink-0">
                      {ev.updated}
                    </span>
                  </div>
                  <p className="text-slate-500 dark:text-slate-400 leading-relaxed">
                    Status: <strong className="text-slate-700 dark:text-slate-200">{ev.status}</strong>
                    {typeof ev.violationCount === 'number'
                      ? ` · ${ev.violationCount} violation${ev.violationCount === 1 ? '' : 's'}`
                      : ''}
                    {ev.reviewer ? ` · ${ev.reviewer}` : ''}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
