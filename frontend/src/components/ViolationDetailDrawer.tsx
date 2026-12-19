import { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  Pencil,
  RotateCcw,
  Scale,
  Sparkles,
  X,
  XCircle,
} from 'lucide-react';
import { ProposalClause, ViolationItem } from '../types/compliance';

interface ViolationDetailDrawerProps {
  violation: ViolationItem | null;
  clause: ProposalClause | null | undefined;
  onClose: () => void;
  onAcceptFix: (violationId: string) => Promise<void> | void;
  onEditFix: (violationId: string, editedText: string, note?: string) => Promise<void> | void;
  onRejectFix: (violationId: string, note?: string) => Promise<void> | void;
  onRevertFix: (violationId: string) => Promise<void> | void;
  onRewriteClause?: (payload: {
    clauseText: string;
    violationId?: string;
    ruleCitation?: string;
    rationale?: string;
    suggestedTemplate?: string;
  }) => Promise<{ rewrittenText: string; explanation: string; modelName: string }>;
}

export function ViolationDetailDrawer({
  violation,
  clause,
  onClose,
  onAcceptFix,
  onEditFix,
  onRejectFix,
  onRevertFix,
  onRewriteClause,
}: ViolationDetailDrawerProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [editDraft, setEditDraft] = useState('');
  const [rejectNote, setRejectNote] = useState('');
  const [rewriting, setRewriting] = useState(false);
  const [rewriteError, setRewriteError] = useState<string | null>(null);
  const [rewriteInfo, setRewriteInfo] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (violation && clause) {
      setIsEditing(false);
      setEditDraft(
        violation.editedText || clause.fixedText || clause.text
      );
      setRejectNote(violation.decisionNote || '');
      setRewriteError(null);
      setRewriteInfo(null);
    }
  }, [violation?.id, clause?.id]);

  if (!violation || !clause) return null;

  const handleAiRewrite = async () => {
    if (!onRewriteClause) return;
    setRewriting(true);
    setRewriteError(null);
    setRewriteInfo(null);
    try {
      const res = await onRewriteClause({
        clauseText: clause.originalText || clause.text,
        violationId: violation.id,
        ruleCitation: violation.regulation,
        rationale: violation.explanation,
        suggestedTemplate: clause.fixedText,
      });
      setEditDraft(res.rewrittenText);
      setIsEditing(true);
      setRewriteInfo(`Drafted by ${res.modelName}: ${res.explanation}`);
    } catch (err) {
      setRewriteError(
        err instanceof Error ? err.message : 'AI rewrite failed.'
      );
    } finally {
      setRewriting(false);
    }
  };

  const runAction = async (fn: () => Promise<void> | void) => {
    setSubmitting(true);
    try {
      await fn();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[55] flex justify-end bg-slate-950/60 backdrop-blur-sm animate-fadeIn"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      role="dialog"
      aria-modal="true"
      aria-labelledby="violation-drawer-title"
    >
      <div className="w-full max-w-2xl bg-white dark:bg-[#0F1524] text-slate-900 dark:text-slate-100 h-full border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col justify-between overflow-y-auto animate-slideInRight">
        <div className="p-4 sm:p-6 space-y-6">
          {/* Header */}
          <div className="flex items-start justify-between gap-4 pb-4 border-b border-slate-200 dark:border-slate-800">
            <div>
              <div className="flex items-center gap-2.5 mb-1.5 text-xs">
                <span
                  className={`font-bold uppercase ${
                    violation.severity === 'violation'
                      ? 'text-rose-500'
                      : 'text-amber-500'
                  }`}
                >
                  {violation.severity}
                </span>
                <span className="text-slate-400">·</span>
                <span className="font-mono text-slate-500 dark:text-slate-400 tabular-nums">
                  Confidence: <strong className="text-indigo-500">{violation.confidence}%</strong>
                </span>
                <span className="text-slate-400">·</span>
                <span className="font-semibold capitalize text-slate-700 dark:text-slate-300">
                  Status: {violation.status}
                </span>
              </div>
              <h2 id="violation-drawer-title" className="text-lg sm:text-xl font-bold">{violation.title}</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Section: {violation.section}
              </p>
              {(violation.reviewedByEmail || violation.reviewedAt) && (
                <p className="text-[11px] font-mono text-slate-400 mt-1">
                  Reviewed by {violation.reviewedByEmail || violation.reviewedBy || 'reviewer'}
                  {violation.reviewedAt
                    ? ` · ${new Date(violation.reviewedAt).toLocaleString()}`
                    : ''}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={onClose}
              className="p-2 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
              aria-label="Close drawer"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          {/* Matched Rule Card */}
          <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/[0.06] p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold text-indigo-500 dark:text-indigo-400 flex items-center gap-1.5">
                <Scale className="h-4 w-4" /> RULE BROKEN: {violation.regulation}
              </span>
              <span className="text-[11px] font-mono text-slate-400">
                Matched Rule
              </span>
            </div>
            <blockquote className="text-xs sm:text-sm italic text-slate-700 dark:text-slate-200 pl-1 py-0.5 leading-relaxed">
              {violation.sourceSnippet}
            </blockquote>
          </div>

          {/* Plain-English Risk Explanation */}
          <div className="space-y-1.5">
            <h3 className="text-xs font-bold text-slate-500 dark:text-slate-400">
              Why This Fails Compliance
            </h3>
            <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
              {violation.explanation}
            </p>
          </div>

          {/* Side-by-Side Diff & Inline Edit */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold text-slate-500 dark:text-slate-400">
                Suggested Fix <span className="hidden sm:inline">(Side-by-Side Comparison)</span>
              </h3>
              <span className="text-xs font-semibold text-emerald-500 tabular-nums">
                +{violation.scoreImpact} Score Boost
              </span>
            </div>

            <div className="grid sm:grid-cols-2 gap-3">
              {/* Original Offending Clause */}
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/[0.05] p-3.5">
                <div className="text-[11px] font-mono font-bold text-rose-500 mb-2 flex items-center gap-1">
                  <XCircle className="h-3.5 w-3.5" /> ORIGINAL CLAUSE
                </div>
                <p className="text-xs sm:text-sm text-slate-700 dark:text-slate-300 leading-relaxed line-through decoration-rose-500/60">
                  {clause.originalText || clause.text}
                </p>
              </div>

              {/* Suggested or Human-Edited Fix */}
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/[0.06] p-3.5">
                <div className="flex items-center justify-between mb-2">
                  <div className="text-[11px] font-mono font-bold text-emerald-500 flex items-center gap-1">
                    <CheckCircle2 className="h-3.5 w-3.5" />{' '}
                    {isEditing
                      ? 'CUSTOM HUMAN EDIT'
                      : violation.status === 'edited'
                      ? 'SAVED CUSTOM EDIT'
                      : 'AI-SUGGESTED REVISION'}
                  </div>
                  <div className="flex items-center gap-2">
                    {onRewriteClause && (
                      <button
                        type="button"
                        disabled={rewriting}
                        onClick={() => void handleAiRewrite()}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-violet-500 hover:underline cursor-pointer disabled:opacity-60"
                      >
                        {rewriting ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Sparkles className="h-3 w-3" />
                        )}
                        {rewriting ? 'Rewriting...' : 'AI Rewrite'}
                      </button>
                    )}
                    {!isEditing && (
                      <button
                        type="button"
                        onClick={() => setIsEditing(true)}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-500 hover:underline cursor-pointer"
                      >
                        <Pencil className="h-3 w-3" /> Edit Text
                      </button>
                    )}
                  </div>
                </div>

                {isEditing ? (
                  <textarea
                    rows={5}
                    aria-label="Edit replacement clause text"
                    value={editDraft}
                    onChange={(e) => setEditDraft(e.target.value)}
                    className="w-full p-2.5 rounded-lg text-xs sm:text-sm bg-white dark:bg-slate-950 border border-indigo-500/50 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                ) : (
                  <p className="text-xs sm:text-sm text-slate-800 dark:text-slate-100 leading-relaxed">
                    {violation.status === 'edited' && violation.editedText
                      ? violation.editedText
                      : clause.fixedText}
                  </p>
                )}
              </div>
            </div>
          </div>

          {rewriteError && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 flex items-center gap-2 text-xs text-rose-700 dark:text-rose-300">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {rewriteError}
            </div>
          )}

          {rewriteInfo && (
            <div className="rounded-xl border border-violet-500/30 bg-violet-500/10 p-3 text-xs text-violet-700 dark:text-violet-200">
              {rewriteInfo}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">
              Reviewer Note (Optional)
            </label>
            <input
              type="text"
              value={rejectNote}
              onChange={(e) => setRejectNote(e.target.value)}
              placeholder="Add rationale if rejecting or customizing..."
              className="w-full px-3 py-2 rounded-xl text-xs bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
        </div>

        {/* Footer Actions */}
        <div className="sticky bottom-0 p-4 sm:p-5 border-t border-slate-200 dark:border-slate-800 bg-slate-50/95 dark:bg-slate-950/95 backdrop-blur flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 order-2 sm:order-1">
            <button
              type="button"
              disabled={submitting}
              onClick={() =>
                void runAction(() =>
                  onRejectFix(violation.id, rejectNote.trim() || undefined)
                )
              }
              className="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-semibold border border-slate-300 dark:border-slate-700 hover:bg-slate-200/60 dark:hover:bg-slate-800 transition cursor-pointer disabled:opacity-60"
            >
              Reject (Keep Original)
            </button>
            {violation.status !== 'open' && (
              <button
                type="button"
                disabled={submitting}
                onClick={() => void runAction(() => onRevertFix(violation.id))}
                className="inline-flex items-center gap-1 px-3 py-2.5 rounded-xl text-xs font-semibold text-slate-500 hover:text-slate-900 dark:hover:text-white cursor-pointer disabled:opacity-60"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reopen
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto justify-end order-1 sm:order-2">
            {isEditing ? (
              <>
                <button
                  type="button"
                  onClick={() => setIsEditing(false)}
                  className="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-semibold border border-slate-300 dark:border-slate-700 cursor-pointer"
                >
                  Cancel Edit
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => {
                    if (editDraft.trim()) {
                      void runAction(() =>
                        onEditFix(
                          violation.id,
                          editDraft.trim(),
                          rejectNote.trim() || undefined
                        )
                      );
                    }
                  }}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-xs sm:text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-500 shadow-lg shadow-indigo-500/25 transition cursor-pointer disabled:opacity-60"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Save Custom Edit (+{violation.scoreImpact} pts)
                </button>
              </>
            ) : (
              <button
                type="button"
                disabled={submitting}
                onClick={() => void runAction(() => onAcceptFix(violation.id))}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-xs sm:text-sm font-semibold text-white bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 shadow-lg shadow-emerald-500/25 transition cursor-pointer disabled:opacity-60"
              >
                <CheckCircle2 className="h-4 w-4" />
                Accept Fix & Re-Verify (+{violation.scoreImpact} pts)
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
