import { useEffect, useState } from 'react';
import { AlertCircle, FileCheck, Loader2, RefreshCw } from 'lucide-react';
import { fetchAuditLogs } from '../services/apiClient';
import { PastProposalRow } from '../types/compliance';

interface AuditLogScreenProps {
  onOpenReportModal: (row: {
    id: string;
    evaluationId?: string;
    title: string;
    score: number | null;
    status?: string;
    hash: string;
  }) => void;
  onOpenEvaluation?: (evaluationId: string) => void;
}

const FRAMEWORKS = ['ALL', 'Corporate Policy', 'Financial Regulations (2024)', 'Industry Guidelines', 'GDPR', 'SOC 2', 'HIPAA'];

export function AuditLogScreen({
  onOpenReportModal,
  onOpenEvaluation,
}: AuditLogScreenProps) {
  const [frameworkFilter, setFrameworkFilter] = useState('ALL');
  const [rows, setRows] = useState<PastProposalRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLogs = async (fw: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchAuditLogs(fw);
      setRows(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to load audit logs.'
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadLogs(frameworkFilter);
  }, [frameworkFilter]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Document Audit History
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Track past compliance reviews from the backend and download review reports for any document.
          </p>
        </div>

        <div className="flex items-center gap-1.5 overflow-x-auto max-w-full pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {FRAMEWORKS.map((fw) => (
            <button
              key={fw}
              type="button"
              onClick={() => setFrameworkFilter(fw)}
              aria-pressed={frameworkFilter === fw}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer whitespace-nowrap ${
                frameworkFilter === fw
                  ? 'bg-indigo-600 text-white shadow-sm shadow-indigo-500/20'
                  : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 hover:border-indigo-500/40'
              }`}
            >
              {fw}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 flex items-center justify-between gap-3 text-xs text-rose-700 dark:text-rose-300">
          <span className="inline-flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            {error}
          </span>
          <button
            type="button"
            onClick={() => void loadLogs(frameworkFilter)}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-600 text-white font-semibold cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      )}

      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/75 overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-[11px] font-mono uppercase text-slate-400">
                <th className="py-3.5 px-4">Record ID</th>
                <th className="py-3.5 px-4">Document Title</th>
                <th className="py-3.5 px-4">Reviewer</th>
                <th className="py-3.5 px-4">Status</th>
                <th className="py-3.5 px-4">Score</th>
                <th className="py-3.5 px-4 text-right">Report</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200/70 dark:divide-slate-800/70 text-sm">
              {loading && (
                <tr>
                  <td colSpan={6} className="py-12 px-4 text-center text-slate-500">
                    <Loader2 className="h-5 w-5 animate-spin inline-block mr-2 text-indigo-500" />
                    Loading audit records...
                  </td>
                </tr>
              )}
              {!loading && rows.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-10 px-4 text-center">
                    <p className="text-sm font-semibold">
                      {frameworkFilter === 'ALL'
                        ? 'No audit records yet'
                        : 'No audit records for this framework'}
                    </p>
                    {frameworkFilter !== 'ALL' && (
                      <button
                        type="button"
                        onClick={() => setFrameworkFilter('ALL')}
                        className="mt-2 text-xs font-semibold text-indigo-500 hover:underline cursor-pointer"
                      >
                        Show all records
                      </button>
                    )}
                  </td>
                </tr>
              )}
              {!loading &&
                rows.map((row) => {
                  const hasScore =
                    typeof row.score === 'number' && Number.isFinite(row.score);
                  const statusClass =
                    row.status === 'Approved'
                      ? 'text-emerald-500'
                      : row.status === 'Non-Compliant' || row.status === 'Failed'
                      ? 'text-rose-500'
                      : row.status === 'Needs Review'
                      ? 'text-amber-500'
                      : 'text-slate-400';

                  return (
                    <tr
                      key={row.evaluationId || row.id}
                      className="hover:bg-slate-50 dark:hover:bg-slate-800/40"
                    >
                      <td className="py-3.5 px-4 font-mono text-xs text-indigo-500">
                        {row.hash}
                      </td>
                      <td className="py-3.5 px-4">
                        <button
                          type="button"
                          onClick={() => {
                            if (row.evaluationId && onOpenEvaluation) {
                              onOpenEvaluation(row.evaluationId);
                            }
                          }}
                          className="text-left cursor-pointer hover:text-indigo-500 transition"
                        >
                          <div className="font-semibold">{row.title}</div>
                          <div className="text-xs text-slate-400">
                            {row.id} · {row.updated}
                          </div>
                        </button>
                      </td>
                      <td className="py-3.5 px-4 text-xs text-slate-500 dark:text-slate-300">
                        {row.reviewer}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className={`text-xs font-semibold ${statusClass}`}>
                          {row.status}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 font-mono font-bold tabular-nums">
                        {hasScore ? (
                          <span
                            className={
                              row.score! >= 90
                                ? 'text-emerald-500'
                                : row.score! >= 70
                                ? 'text-amber-500'
                                : 'text-rose-500'
                            }
                          >
                            {Math.round(row.score!)}%
                          </span>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <button
                          type="button"
                          onClick={() =>
                            onOpenReportModal({
                              id: row.id,
                              evaluationId: row.evaluationId,
                              title: row.title,
                              score: hasScore ? row.score : null,
                              status: row.status,
                              hash: row.hash,
                            })
                          }
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-indigo-500/10 text-indigo-500 hover:bg-indigo-500/20 transition cursor-pointer whitespace-nowrap"
                        >
                          <FileCheck className="h-3.5 w-3.5" />
                          View Report
                        </button>
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
