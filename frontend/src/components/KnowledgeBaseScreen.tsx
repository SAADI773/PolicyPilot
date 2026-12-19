import { FormEvent, useEffect, useState } from 'react';
import { AlertCircle, Loader2, Lock, Plus, Search, Shield, Sparkles, Upload, X } from 'lucide-react';
import { searchRules } from '../services/apiClient';
import {
  RegulationItem,
  SemanticSearchResult,
  UserRole,
} from '../types/compliance';

interface KnowledgeBaseScreenProps {
  regulations: RegulationItem[];
  loading?: boolean;
  error?: string | null;
  onRetryLoad?: () => void;
  userRole: UserRole;
  onAddRegulation: (payload: {
    code?: string;
    title: string;
    category: string;
    ruleText: string;
    keywords: string[];
    compliantTemplate?: string;
    rationale?: string;
    tags?: string[];
  }) => Promise<void>;
  onToggleRegulationStatus: (regId: string) => Promise<void>;
  onOpenLogin?: () => void;
}

export function KnowledgeBaseScreen({
  regulations,
  loading = false,
  error = null,
  onRetryLoad,
  userRole,
  onAddRegulation,
  onToggleRegulationStatus,
  onOpenLogin,
}: KnowledgeBaseScreenProps) {
  const isAdmin = userRole === 'admin';
  const [semanticQuery, setSemanticQuery] = useState(
    'purchase approval CFO vendor quote'
  );
  const [searchResults, setSearchResults] = useState<SemanticSearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [savingRule, setSavingRule] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const [newCode, setNewCode] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newCategory, setNewCategory] = useState('procurement');
  const [newRuleText, setNewRuleText] = useState('');
  const [newKeywords, setNewKeywords] = useState('');
  const [newCompliantTemplate, setNewCompliantTemplate] = useState('');

  useEffect(() => {
    const q = semanticQuery.trim();
    if (!q) {
      setSearchResults([]);
      setSearchError(null);
      setSearching(false);
      return;
    }

    let active = true;
    const timer = window.setTimeout(() => {
      setSearching(true);
      setSearchError(null);
      searchRules(q, 10)
        .then((res) => {
          if (active) setSearchResults(res);
        })
        .catch((err) => {
          if (active) {
            setSearchResults([]);
            setSearchError(
              err instanceof Error ? err.message : 'Rule search failed.'
            );
          }
        })
        .finally(() => {
          if (active) setSearching(false);
        });
    }, 250);

    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [semanticQuery, regulations]);

  const totalChunks = regulations.reduce((acc, r) => acc + r.chunks, 0);

  const handleAddPolicy = async (e: FormEvent) => {
    e.preventDefault();
    if (!isAdmin) return;
    if (!newTitle.trim() || !newRuleText.trim()) return;

    const keywords = newKeywords
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    setSavingRule(true);
    setModalError(null);
    try {
      await onAddRegulation({
        code: newCode.trim().toUpperCase() || undefined,
        title: newTitle.trim(),
        category: newCategory.trim() || 'procurement',
        ruleText: newRuleText.trim(),
        keywords,
        compliantTemplate: newCompliantTemplate.trim() || undefined,
        rationale: `Violates ${newTitle.trim()} compliance requirements.`,
        tags: ['Custom', 'Rule'],
      });
      setNewCode('');
      setNewTitle('');
      setNewRuleText('');
      setNewKeywords('');
      setNewCompliantTemplate('');
      setShowUploadModal(false);
    } catch (err) {
      setModalError(
        err instanceof Error ? err.message : 'Unable to save rule.'
      );
    } finally {
      setSavingRule(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Compliance Rule Library (Knowledge Base)
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 tabular-nums">
            {totalChunks.toLocaleString()} rule sections indexed across{' '}
            {regulations.filter((r) => r.status === 'Active').length} active rulebooks.
          </p>
        </div>
        {isAdmin ? (
          <button
            type="button"
            onClick={() => setShowUploadModal(true)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-indigo-600 hover:bg-indigo-500 text-white shadow-lg shadow-indigo-500/20 transition cursor-pointer whitespace-nowrap"
          >
            <Plus className="h-4 w-4" />
            Add Policy Rule
          </button>
        ) : (
          <span className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700 bg-slate-100/80 dark:bg-slate-800/70 text-slate-500 dark:text-slate-400 whitespace-nowrap">
            <Lock className="h-3.5 w-3.5" />
            Read-only (Reviewer)
          </span>
        )}
      </div>

      {/* Role-based access notice */}
      {isAdmin ? (
        <div className="rounded-xl border border-violet-500/25 bg-violet-500/[0.06] px-4 py-3 text-xs text-violet-800 dark:text-violet-200 flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2 font-medium">
            <Shield className="h-4 w-4 text-violet-500 shrink-0" />
            Admin access enabled — you can add new rules and toggle rulebooks between Active and Paused.
          </span>
          <span className="font-mono text-[10px] uppercase tracking-wider text-violet-600 dark:text-violet-300">
            Role: Admin
          </span>
        </div>
      ) : (
        <div className="rounded-xl border border-amber-500/25 bg-amber-500/[0.06] px-4 py-3 text-xs text-amber-900 dark:text-amber-200 flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2 font-medium">
            <Lock className="h-4 w-4 text-amber-500 shrink-0" />
            Reviewer access — you can search active rules and create or evaluate proposals. Only Admins can add or toggle Knowledge Base rules.
          </span>
          {onOpenLogin && (
            <button
              type="button"
              onClick={onOpenLogin}
              className="font-semibold text-indigo-600 dark:text-indigo-400 hover:underline cursor-pointer whitespace-nowrap"
            >
              Sign in as Admin
            </button>
          )}
        </div>
      )}

      {/* Live Rule Search Box */}
      <div className="rounded-2xl border border-indigo-500/30 bg-white dark:bg-slate-900/80 backdrop-blur-xl p-5 space-y-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-mono font-bold text-indigo-500 flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5" /> SEARCH ACTIVE RULES &amp; LEGAL GUIDES
          </span>
          <span className="text-xs text-slate-400">
            {searching ? 'Searching...' : `${searchResults.length} matching passage${searchResults.length === 1 ? '' : 's'}`}
          </span>
        </div>

        <div className="relative">
          <Search className="h-4 w-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={semanticQuery}
            onChange={(e) => setSemanticQuery(e.target.value)}
            placeholder="Query legal obligations (e.g., cross-border transfer, AES-256, AI model training)..."
            className="w-full pl-10 pr-4 py-3 rounded-xl text-sm bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            'purchase approval CFO vendor quote',
            'sole source justification competitive tender',
            'confidentiality NDA personal data processing',
            'security breach notification 72 hours',
          ].map((chip) => (
            <button
              key={chip}
              type="button"
              onClick={() => setSemanticQuery(chip)}
              className="text-xs px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-indigo-500/15 hover:text-indigo-500 transition cursor-pointer"
            >
              {chip}
            </button>
          ))}
        </div>

        <div aria-live="polite" className="space-y-2.5 pt-2">
          {searchError && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 flex items-center gap-2 text-xs text-rose-700 dark:text-rose-300">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {searchError}
            </div>
          )}
          {searching ? (
            <div className="space-y-2.5" aria-label="Searching rules">
              {[0, 1].map((i) => (
                <div
                  key={i}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 animate-pulse"
                >
                  <div className="h-3 w-40 rounded bg-slate-200 dark:bg-slate-800 mb-2" />
                  <div className="h-3 w-full rounded bg-slate-200 dark:bg-slate-800 mb-1.5" />
                  <div className="h-3 w-2/3 rounded bg-slate-200 dark:bg-slate-800" />
                </div>
              ))}
            </div>
          ) : searchResults.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 px-4 py-6 text-center text-xs text-slate-400">
              No matching passages found. Try another legal concept or clear the search.
            </div>
          ) : (
            searchResults.slice(0, 3).map((res) => (
              <div
                key={res.id}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/80 dark:bg-slate-950/60 p-3.5"
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="text-xs font-mono font-bold text-indigo-500">
                    {res.regCode} · {res.article}
                  </span>
                  <span className="text-[11px] font-mono font-semibold text-emerald-500 tabular-nums">
                    {res.similarity}% Match
                  </span>
                </div>
                <p className="text-xs sm:text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                  “{res.text}”
                </p>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Indexed Frameworks Grid */}
      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 flex items-center justify-between gap-3 text-xs text-rose-700 dark:text-rose-300">
          <span className="inline-flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            {error}
          </span>
          {onRetryLoad && (
            <button
              type="button"
              onClick={onRetryLoad}
              className="px-3 py-1.5 rounded-lg bg-rose-600 text-white font-semibold cursor-pointer"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {loading ? (
        <div className="py-12 text-center text-sm text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin inline-block mr-2 text-indigo-500" />
          Loading rules from backend...
        </div>
      ) : regulations.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
          No policies or rules found in the database yet.
        </div>
      ) : (
      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {regulations.map((reg) => (
          <div
            key={reg.id}
            className={`rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/75 p-5 flex flex-col justify-between space-y-4 transition hover:border-indigo-500/35 hover:shadow-md hover:shadow-indigo-500/5 ${
              reg.status === 'Paused' ? 'opacity-65' : ''
            }`}
          >
            <div>
              <div className="flex items-center justify-between gap-2 mb-2">
                <span className="text-xs font-mono font-bold text-indigo-500 truncate">
                  {reg.code}
                </span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={reg.status === 'Active'}
                  aria-disabled={!isAdmin}
                  disabled={!isAdmin}
                  title={
                    isAdmin
                      ? `${reg.status === 'Active' ? 'Pause' : 'Activate'} ${reg.title}`
                      : 'Admin role required to toggle Knowledge Base rules'
                  }
                  aria-label={`${reg.status === 'Active' ? 'Pause' : 'Activate'} ${reg.title}${!isAdmin ? ' (Admin only)' : ''}`}
                  onClick={() => {
                    if (isAdmin) void onToggleRegulationStatus(reg.id);
                  }}
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2 py-1 text-[11px] font-semibold transition ${
                    isAdmin ? 'cursor-pointer' : 'cursor-not-allowed opacity-75'
                  } ${
                    reg.status === 'Active'
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                      : 'border-slate-300 dark:border-slate-700 text-slate-500 dark:text-slate-400'
                  }`}
                >
                  {!isAdmin && <Lock className="h-2.5 w-2.5" />}
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      reg.status === 'Active' ? 'bg-emerald-500' : 'bg-slate-400'
                    }`}
                  />
                  {reg.status}
                </button>
              </div>
              <h3 className="font-bold text-base">{reg.title}</h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                {reg.category}
              </p>
              {reg.passages[0] && (
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-2.5 line-clamp-2 leading-relaxed">
                  {reg.passages[0].text}
                </p>
              )}
            </div>

            <div className="space-y-2.5">
              <div className="flex flex-wrap gap-1.5">
                {reg.tags.slice(0, 4).map((tag) => (
                  <span
                    key={tag}
                    className="rounded-md bg-slate-100 dark:bg-slate-800/80 px-2 py-0.5 text-[10px] font-mono text-slate-500 dark:text-slate-400"
                  >
                    {tag}
                  </span>
                ))}
              </div>
              <div className="pt-3 border-t border-slate-200/70 dark:border-slate-800 flex items-center justify-between gap-2 text-xs text-slate-400 font-mono tabular-nums">
                <span>{reg.chunks.toLocaleString()} rule sections</span>
                <span className="whitespace-nowrap">Updated {reg.lastUpdated}</span>
              </div>
            </div>
          </div>
        ))}
      </div>
      )}

      {/* Add Rule / Ingest Policy Modal */}
      {isAdmin && showUploadModal && (
        <div
          className="fixed inset-0 z-[55] flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-3 sm:p-4 animate-fadeIn"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setShowUploadModal(false);
          }}
        >
          <form
            onSubmit={handleAddPolicy}
            role="dialog"
            aria-modal="true"
            aria-labelledby="add-rule-title"
            className="w-full max-w-lg rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-6 space-y-4 shadow-2xl max-h-[90vh] overflow-y-auto animate-slideUp"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Upload className="h-4 w-4 text-indigo-500" />
                <h3 id="add-rule-title" className="font-bold text-lg">Add Compliance Rule or Policy</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowUploadModal(false)}
                aria-label="Close add rule form"
                className="p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="rule-code" className="block text-xs font-semibold text-slate-500 mb-1">
                  Rule Code
                </label>
                <input
                  id="rule-code"
                  type="text"
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                  placeholder="ISO-42001"
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm font-mono"
                />
              </div>
              <div>
                <label htmlFor="rule-category" className="block text-xs font-semibold text-slate-500 mb-1">
                  Category
                </label>
                <input
                  id="rule-category"
                  type="text"
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm"
                />
              </div>
            </div>

            <div>
                              <label htmlFor="rule-title" className="block text-xs font-semibold text-slate-500 mb-1">
                  Rule Title
                </label>
                <input
                  id="rule-title"
                  type="text"
                  required
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="e.g., Mandatory Encryption & Breach Reporting"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-500 mb-1">
                Rule Requirement & Rationale
              </label>
              <textarea
                rows={2}
                required
                value={newRuleText}
                onChange={(e) => setNewRuleText(e.target.value)}
                placeholder="Describe what is prohibited or mandated..."
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-500 mb-1">
                Trigger Keywords (comma-separated)
              </label>
              <input
                type="text"
                value={newKeywords}
                onChange={(e) => setNewKeywords(e.target.value)}
                placeholder="e.g., plaintext, without consent, 30 days"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm font-mono"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-500 mb-1">
                Suggested Compliant Clause Rewrite
              </label>
              <textarea
                rows={2}
                value={newCompliantTemplate}
                onChange={(e) => setNewCompliantTemplate(e.target.value)}
                placeholder="Wording Policy Agent will propose when this rule triggers..."
                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm"
              />
            </div>

            {modalError && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 flex items-center gap-2 text-xs text-rose-700 dark:text-rose-300">
                <AlertCircle className="h-4 w-4 shrink-0" />
                {modalError}
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowUploadModal(false)}
                className="px-4 py-2 rounded-xl text-xs font-semibold border border-slate-300 dark:border-slate-700 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingRule}
                className="px-4 py-2 rounded-xl text-xs font-semibold bg-indigo-600 text-white cursor-pointer disabled:opacity-60"
              >
                {savingRule ? 'Saving...' : 'Embed & Activate Rule'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
