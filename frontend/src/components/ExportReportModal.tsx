import { useEffect, useState } from 'react';
import { AlertCircle, Award, Download, Loader2, X } from 'lucide-react';
import { fetchEvaluationReport } from '../services/apiClient';
import {
  ComplianceReportData,
  ProposalDocument,
  ViolationItem,
} from '../types/compliance';

interface ExportReportModalProps {
  report: {
    id: string;
    evaluationId?: string;
    title: string;
    score: number | null;
    status?: string;
    hash?: string;
  } | null;
  doc: ProposalDocument | null;
  violations: Record<string, ViolationItem>;
  onClose: () => void;
}

export function ExportReportModal({
  report,
  doc,
  violations,
  onClose,
}: ExportReportModalProps) {
  const [downloaded, setDownloaded] = useState(false);
  const [backendReport, setBackendReport] =
    useState<ComplianceReportData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDownloaded(false);
    setBackendReport(null);
    setError(null);
    if (!report?.evaluationId) return;

    let active = true;
    setLoading(true);
    fetchEvaluationReport(report.evaluationId)
      .then((res) => {
        if (active) setBackendReport(res);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : 'Unable to load evaluation report from backend.'
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [report?.evaluationId, report?.id]);

  if (!report) return null;

  const displayScore =
    backendReport !== null ? backendReport.complianceScore : report.score;
  const hasScore =
    typeof displayScore === 'number' && Number.isFinite(displayScore);
  const displayHash =
    backendReport?.verificationHash || report.hash || '—';
  const displayTitle = backendReport?.title || report.title;
  const displayClauses = backendReport?.clauses ?? doc?.clauses ?? [];

  const getClauseStatus = (c: (typeof displayClauses)[number]) => {
    if (backendReport) {
      const ids =
        c.violationIds && c.violationIds.length > 0
          ? c.violationIds
          : c.violationId
          ? [c.violationId]
          : [];
      const matching = backendReport.violationsSummary.filter((v) =>
        ids.includes(v.id)
      );
      if (matching.length === 0) return 'Passed';
      if (matching.some((v) => v.status === 'open')) return 'Needs Review';
      if (matching.every((v) => v.status === 'rejected')) return 'Kept Original';
      if (matching.some((v) => v.status === 'edited')) return 'Edited & Approved';
      return 'Fixed';
    }
    const v = c.violationId ? violations[c.violationId] : null;
    return v?.status === 'edited'
      ? 'Edited & Approved'
      : v?.status === 'accepted'
      ? 'Fixed'
      : v?.status === 'rejected'
      ? 'Kept Original'
      : v
      ? 'Needs Review'
      : 'Passed';
  };

  const handleDownloadJson = () => {
    const payload = backendReport ?? {
      platform: 'PolicyPilot',
      proposalId: report.id,
      title: displayTitle,
      complianceScore: displayScore,
      result: report.status ?? null,
      verificationHash: displayHash,
      timestamp: new Date().toISOString(),
      clausesAudited: displayClauses.length,
      violationsSummary: Object.values(violations),
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${report.id}-Compliance-Report.json`;
    a.click();
    URL.revokeObjectURL(url);
    setDownloaded(true);
  };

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
        aria-labelledby="export-report-title"
        className="w-full max-w-2xl rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xl overflow-hidden animate-slideUp"
      >
        <div className="p-5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50 dark:bg-slate-950">
          <div className="flex items-center gap-2">
            <Award className="h-5 w-5 text-emerald-500" />
            <span id="export-report-title" className="font-bold">
              Compliance Review Report
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close report"
            className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-800 cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-4 sm:p-6 space-y-5 max-h-[70vh] overflow-y-auto">
          {loading && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin text-indigo-500" />
              Loading report from backend...
            </div>
          )}

          {error && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 flex items-center gap-2 text-xs text-rose-700 dark:text-rose-300">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl border border-emerald-500/30 bg-emerald-500/[0.06]">
            <div>
              <div className="text-xs font-mono text-emerald-500 uppercase">
                Verified Review Summary
              </div>
              <h3 className="text-lg font-bold mt-0.5">{displayTitle}</h3>
              <p className="text-xs font-mono text-slate-400 mt-1">
                Record ID: {displayHash}
              </p>
              {(backendReport?.result || report.status) && (
                <p className="text-xs font-mono text-slate-500 dark:text-slate-300 mt-0.5 uppercase">
                  Result: {backendReport?.result || report.status}
                </p>
              )}
            </div>
            <div className="text-right tabular-nums">
              <div
                className={`text-3xl font-extrabold ${
                  !hasScore
                    ? 'text-slate-400'
                    : displayScore! >= 90
                    ? 'text-emerald-500'
                    : displayScore! >= 70
                    ? 'text-amber-500'
                    : 'text-rose-500'
                }`}
              >
                {hasScore ? `${Math.round(displayScore!)}%` : '—'}
              </div>
              <div className="text-xs text-slate-400">Compliance Score</div>
            </div>
          </div>

          <div className="space-y-2">
            <h4 className="text-xs font-bold text-slate-400">
              Clause-by-Clause Review Summary
            </h4>
            {displayClauses.length === 0 ? (
              <p className="text-xs text-slate-400">No clauses available.</p>
            ) : (
              displayClauses.map((c) => {
                const status = getClauseStatus(c);
                return (
                  <div
                    key={c.id}
                    className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs"
                  >
                    <span className="font-semibold">{c.section}</span>
                    <span
                      className={`font-mono font-semibold ${
                        status === 'Needs Review'
                          ? 'text-rose-500'
                          : status === 'Kept Original'
                          ? 'text-slate-400'
                          : 'text-emerald-500'
                      }`}
                    >
                      {status}
                    </span>
                  </div>
                );
              })
            )}
          </div>
        </div>

        <div className="p-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3 bg-slate-50 dark:bg-slate-950">
          <span role="status" aria-live="polite" className="text-xs text-slate-400">
            {downloaded ? 'Report downloaded (.JSON)' : 'Ready to export'}
          </span>
          <div className="flex gap-2 ml-auto">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-semibold border border-slate-300 dark:border-slate-700 cursor-pointer"
            >
              Close
            </button>
            <button
              type="button"
              onClick={handleDownloadJson}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              Download Report (.JSON)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
