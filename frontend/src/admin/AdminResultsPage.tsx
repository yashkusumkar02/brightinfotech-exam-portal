import React, { useCallback, useEffect, useState } from 'react';
import { Award, CheckCircle2, Eye, FileDown, FileSpreadsheet, Globe, Lock, Search } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { ResultScorecard } from '../components/ResultScorecard';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadFileWithAuth } from '../services/api';
import { Batch, Exam, ResultSummary } from '../types';

export const AdminResultsPage: React.FC = () => {
  const { showToast } = useToast();
  const [results, setResults] = useState<ResultSummary[]>([]);
  const [exams, setExams] = useState<Exam[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [loading, setLoading] = useState(true);
  const [examFilter, setExamFilter] = useState('');
  const [batchFilter, setBatchFilter] = useState('');
  const [search, setSearch] = useState('');
  const [selectedReport, setSelectedReport] = useState<ResultSummary | null>(null);

  const buildFilterQuery = useCallback(() => {
    const qs = new URLSearchParams();
    if (examFilter) qs.set('exam_id', examFilter);
    if (batchFilter) qs.set('batch_id', batchFilter);
    if (search.trim()) qs.set('search', search.trim());
    return qs.toString();
  }, [examFilter, batchFilter, search]);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildFilterQuery();
      const [rList, eList, bList] = await Promise.all([
        apiRequest<ResultSummary[]>(`/admin/results?${qs}`),
        apiRequest<Exam[]>('/admin/exams'),
        apiRequest<Batch[]>('/admin/batches'),
      ]);
      setResults(rList);
      setExams(eList);
      setBatches(bList);
    } catch (err: any) {
      showToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [buildFilterQuery, showToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const toggleReleaseExamResults = async (exam: Exam) => {
    try {
      const nextReleased = !exam.results_released;
      await apiRequest(`/admin/exams/${exam.id}/release-results?released=${nextReleased}`, {
        method: 'POST',
      });
      showToast(
        nextReleased
          ? `Published results for "${exam.title}". Students can now view full scorecards, fail analysis & weak areas.`
          : `Unpublished results for "${exam.title}". Hidden from student dashboards.`,
        'success',
      );
      loadData();
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const passCount = results.filter((r) => r.passed).length;
  const avgPct = results.length ? (results.reduce((s, r) => s + r.percentage, 0) / results.length).toFixed(1) : '0.0';
  const passRate = results.length ? ((passCount / results.length) * 100).toFixed(1) : '0.0';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Results & Performance Analytics</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Student & batch analytics, AI insights, topic/difficulty breakdowns, Excel (.xlsx) & PDF exports.
          </p>
        </div>
        <button
          onClick={() => downloadFileWithAuth(`/admin/results/export-excel?${buildFilterQuery()}`, 'BrightInfoTech_Results.xlsx')}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 text-sm font-semibold"
        >
          <FileSpreadsheet className="w-4 h-4" /> Export Excel (.xlsx)
        </button>
      </div>

      {/* Analytics KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
          <p className="text-xs text-slate-500">Evaluated Attempts</p>
          <p className="text-2xl font-bold mt-1">{results.length}</p>
        </div>
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
          <p className="text-xs text-slate-500">Passed / Failed</p>
          <p className="text-2xl font-bold mt-1 text-emerald-600">{passCount} / {results.length - passCount}</p>
        </div>
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
          <p className="text-xs text-slate-500">Pass Rate</p>
          <p className="text-2xl font-bold mt-1">{passRate}%</p>
        </div>
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
          <p className="text-xs text-slate-500">Average Score</p>
          <p className="text-2xl font-bold mt-1">{avgPct}%</p>
        </div>
      </div>

      {/* Publish Results & Student Visibility Controls */}
      {exams.length > 0 && (
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-xs font-semibold uppercase text-slate-500">Publish Results to Student Portals</h2>
              <p className="text-[11px] text-slate-400">
                Publishing unlocks full scorecards for candidates (marks, cutoff shortfall / fail reason, weak areas, rank &amp; question review).
              </p>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {exams.map((ex) => {
              const exResults = results.filter((r) => r.exam_id === ex.id);
              const exPass = exResults.filter((r) => r.passed).length;
              return (
                <div
                  key={ex.id}
                  className={`rounded-xl border p-3 flex items-center justify-between gap-3 transition ${
                    ex.results_released
                      ? 'bg-emerald-50/60 border-emerald-200 dark:bg-emerald-950/30 dark:border-emerald-800'
                      : 'bg-slate-50/70 border-slate-200 dark:bg-slate-800/50 dark:border-slate-700'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="font-semibold text-xs text-slate-900 dark:text-white truncate">{ex.title}</div>
                    <div className="text-[11px] text-slate-500">
                      {exResults.length > 0
                        ? `${exResults.length} evaluated • ${exPass} Pass / ${exResults.length - exPass} Fail`
                        : `Status: ${ex.status}`}
                    </div>
                  </div>
                  <button
                    onClick={() => toggleReleaseExamResults(ex)}
                    className={`shrink-0 inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                      ex.results_released
                        ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                        : 'bg-indigo-600 hover:bg-indigo-700 text-white'
                    }`}
                  >
                    {ex.results_released ? <CheckCircle2 className="w-3.5 h-3.5" /> : <Globe className="w-3.5 h-3.5" />}
                    {ex.results_released ? 'Published' : 'Publish Results'}
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search student or exam..."
            className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 pl-10 pr-3 py-2 text-sm"
          />
        </div>
        <select value={examFilter} onChange={(e) => setExamFilter(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-3 py-2 text-sm">
          <option value="">All Examinations</option>
          {exams.map((e) => <option key={e.id} value={e.id}>{e.title}</option>)}
        </select>
        <select value={batchFilter} onChange={(e) => setBatchFilter(e.target.value)} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-3 py-2 text-sm">
          <option value="">All Batches</option>
          {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
      </div>

      {/* Results Table */}
      {loading ? (
        <LoadingSpinner label="Loading evaluation reports..." />
      ) : (
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Student</th>
                <th className="px-4 py-3 text-left">Batch / Exam</th>
                <th className="px-4 py-3 text-left">Score</th>
                <th className="px-4 py-3 text-left">Percentage / Accuracy</th>
                <th className="px-4 py-3 text-left">Objective / Coding</th>
                <th className="px-4 py-3 text-left">Outcome</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {results.map((r) => (
                <tr key={r.report_id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-3">
                    <div className="font-semibold">{r.student_name}</div>
                    <div className="text-xs font-mono text-slate-500">{r.student_code}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium">{r.exam_title}</div>
                    <div className="text-xs text-slate-500">{r.batch_name || 'Unassigned'}</div>
                  </td>
                  <td className="px-4 py-3 font-bold">{r.obtained_marks} / {r.total_marks}</td>
                  <td className="px-4 py-3">
                    <span className="font-semibold">{r.percentage}%</span>
                    {typeof r.accuracy_percentage === 'number' && (
                      <div className="text-xs text-slate-500">Accuracy: {r.accuracy_percentage}%</div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    Obj: {r.mcq_score} • Code: {r.coding_score}
                  </td>
                  <td className="px-4 py-3">
                    <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold ${r.passed ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'}`}>
                      <Award className="w-3 h-3" /> {r.passed ? 'PASS' : 'FAIL'}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      onClick={() => setSelectedReport(r)}
                      className="inline-flex items-center gap-1 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 px-2.5 py-1.5 text-xs font-semibold"
                    >
                      <Eye className="w-3.5 h-3.5" /> Breakdown
                    </button>
                    <button
                      onClick={() => downloadFileWithAuth(`/admin/results/${r.attempt_id}/pdf`, `Result_${r.student_code}.pdf`)}
                      className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 text-indigo-700 hover:bg-indigo-100 px-2.5 py-1.5 text-xs font-semibold"
                    >
                      <FileDown className="w-3.5 h-3.5" /> PDF
                    </button>
                  </td>
                </tr>
              ))}
              {results.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-10 text-center text-slate-400">No examination results match your filters.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Detailed Breakdown Modal */}
      <Modal
        open={Boolean(selectedReport)}
        onClose={() => setSelectedReport(null)}
        title={selectedReport ? `${selectedReport.student_name} (${selectedReport.student_code})` : ''}
        subtitle={
          selectedReport
            ? `${selectedReport.exam_title} • Score: ${selectedReport.obtained_marks}/${selectedReport.total_marks} (${selectedReport.percentage}%) • ${selectedReport.results_released ? 'Published to Student' : 'Unpublished Draft'}`
            : undefined
        }
        size="4xl"
        footer={
          <div className="flex items-center gap-2">
            {selectedReport && (
              <button
                type="button"
                onClick={() => downloadFileWithAuth(`/admin/results/${selectedReport.attempt_id}/pdf`, `Result_${selectedReport.student_code}.pdf`)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 text-sm font-semibold"
              >
                <FileDown className="w-4 h-4" /> Download PDF
              </button>
            )}
            <button
              type="button"
              onClick={() => setSelectedReport(null)}
              className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium"
            >
              Close
            </button>
          </div>
        }
      >
        {selectedReport && <ResultScorecard report={selectedReport} />}
      </Modal>
    </div>
  );
};
