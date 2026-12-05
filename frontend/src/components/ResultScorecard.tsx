import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Award,
  BarChart3,
  CheckCircle2,
  Clock,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingUp,
  XCircle,
} from 'lucide-react';
import { ResultSummary } from '../types';

interface ResultScorecardProps {
  report: ResultSummary;
  showHeaderMeta?: boolean;
}

export const ResultScorecard: React.FC<ResultScorecardProps> = ({ report, showHeaderMeta = false }) => {
  const [reviewFilter, setReviewFilter] = useState<'all' | 'missed' | 'weak'>('all');

  const passingMarks =
    typeof report.passing_marks === 'number' && report.passing_marks > 0
      ? report.passing_marks
      : Math.round(((report.passing_percentage || 40) / 100) * report.total_marks * 100) / 100;
  const passingPct =
    typeof report.passing_percentage === 'number' && report.passing_percentage > 0
      ? report.passing_percentage
      : report.total_marks > 0
      ? Math.round((passingMarks / report.total_marks) * 1000) / 10
      : 40;
  const marksDelta = Math.round((report.obtained_marks - passingMarks) * 100) / 100;

  const topicRows = useMemo(
    () =>
      Array.isArray(report.topic_breakdown)
        ? report.topic_breakdown.map((t: any) => ({
            topic: t.topic,
            obtained: t.obtained ?? t.earned ?? 0,
            total: t.total ?? t.possible ?? 0,
            percentage: t.percentage ?? 0,
          }))
        : Object.entries(report.topic_breakdown || {}).map(([topic, td]: [string, any]) => ({
            topic,
            obtained: td.earned ?? td.obtained ?? 0,
            total: td.possible ?? td.total ?? 0,
            percentage: td.percentage ?? 0,
          })),
    [report.topic_breakdown],
  );

  const weakTopicSet = useMemo(
    () => new Set((report.weak_areas || []).map((w) => w.topic)),
    [report.weak_areas],
  );

  const filteredQuestions = useMemo(() => {
    const items = report.question_review || [];
    if (reviewFilter === 'missed') {
      return items.filter((q) => q.status === 'incorrect' || q.status === 'unanswered' || q.status === 'partial');
    }
    if (reviewFilter === 'weak') {
      return items.filter((q) => weakTopicSet.has(q.topic) || q.status === 'incorrect' || q.status === 'unanswered');
    }
    return items;
  }, [report.question_review, reviewFilter, weakTopicSet]);

  const diffRows = useMemo(
    () =>
      Array.isArray(report.difficulty_breakdown)
        ? report.difficulty_breakdown
        : Object.entries(report.difficulty_breakdown || {}).map(([diff, dd]: [string, any]) => ({
            difficulty: diff,
            obtained: dd.earned ?? dd.obtained ?? 0,
            total: dd.possible ?? dd.total ?? 0,
            questions: dd.count ?? dd.questions ?? 0,
            percentage: dd.percentage ?? 0,
          })),
    [report.difficulty_breakdown],
  );

  const timeMin = Math.round(((report.time_taken_seconds || 0) / 60) * 10) / 10;

  return (
    <div className="space-y-6">
      {showHeaderMeta && (
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 dark:border-slate-800 pb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">
                Official Scorecard
              </span>
              {report.student_code && (
                <span className="text-xs font-mono text-slate-500">ID: {report.student_code}</span>
              )}
              {report.cohort_stats && report.cohort_stats.total_candidates > 0 && (
                <span className="text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                  Rank #{report.cohort_stats.rank} of {report.cohort_stats.total_candidates} ({report.cohort_stats.percentile}th percentile)
                </span>
              )}
            </div>
            <h1 className="text-2xl font-bold mt-1 text-slate-900 dark:text-white">{report.exam_title}</h1>
            <p className="text-xs text-slate-500">
              {report.student_name ? `${report.student_name} • ` : ''}
              {report.course_name ? `${report.course_name} • ` : ''}
              Evaluated {new Date(report.generated_at).toLocaleString()}
            </p>
          </div>
          <div
            className={`px-4 py-2 rounded-2xl text-sm font-bold flex items-center gap-2 border ${
              report.passed
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800'
                : 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800'
            }`}
          >
            <Award className="w-4 h-4" /> {report.passed ? 'PASSED / QUALIFIED' : 'FAILED / NOT QUALIFIED'}
          </div>
        </div>
      )}

      {/* Marks & Passing Cutoff Gauge */}
      <div className="rounded-2xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/80 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div>
            <span className="font-bold text-slate-800 dark:text-slate-100">
              Marks Scored: {report.obtained_marks} / {report.total_marks} ({report.percentage}%)
            </span>
            <span className="ml-2 text-slate-500">• Passing Cutoff: {passingMarks} marks ({passingPct}%)</span>
          </div>
          <span className={`font-bold ${report.passed ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>
            {report.passed
              ? `+${marksDelta} marks above passing cutoff`
              : `${Math.abs(marksDelta)} marks short of passing cutoff`}
          </span>
        </div>
        <div className="relative w-full h-3.5 rounded-full bg-slate-200 dark:bg-slate-900 overflow-hidden">
          <div
            className={`h-full rounded-full transition-all ${report.passed ? 'bg-emerald-500' : 'bg-rose-500'}`}
            style={{ width: `${Math.min(100, Math.max(0, report.percentage))}%` }}
          />
          <div
            title={`Passing Cutoff (${passingPct}%)`}
            className="absolute top-0 bottom-0 w-0.5 bg-slate-900 dark:bg-white"
            style={{ left: `${Math.min(99, Math.max(1, passingPct))}%` }}
          />
        </div>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="p-3.5 rounded-xl bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-100 dark:border-indigo-900">
          <div className="text-[11px] text-indigo-600 dark:text-indigo-300 font-semibold">Total Marks</div>
          <div className="text-lg font-bold text-slate-900 dark:text-white">{report.obtained_marks} / {report.total_marks}</div>
        </div>
        <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700/70">
          <div className="text-[11px] text-slate-500 font-semibold">Percentage / Accuracy</div>
          <div className="text-lg font-bold">{report.percentage}% <span className="text-xs font-normal text-slate-500">({report.accuracy_percentage ?? report.percentage}%)</span></div>
        </div>
        <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700/70">
          <div className="text-[11px] text-slate-500 font-semibold">Rank &amp; Percentile</div>
          <div className="text-lg font-bold">
            {report.cohort_stats ? `#${report.cohort_stats.rank}/${report.cohort_stats.total_candidates}` : '—'}
            {report.cohort_stats && (
              <span className="block text-[11px] font-medium text-indigo-500">{report.cohort_stats.percentile}%ile</span>
            )}
          </div>
        </div>
        <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700/70">
          <div className="text-[11px] text-slate-500 font-semibold">Objective / Coding</div>
          <div className="text-lg font-bold">{report.mcq_score} / {report.coding_score}</div>
        </div>
        <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700/70">
          <div className="text-[11px] text-slate-500 font-semibold">Correct / Wrong / Skip</div>
          <div className="text-base font-bold">
            <span className="text-emerald-600">{report.correct_count ?? 0}</span> /{' '}
            <span className="text-rose-500">{report.incorrect_count ?? 0}</span> /{' '}
            <span className="text-slate-400">{report.unanswered_count ?? 0}</span>
          </div>
        </div>
        <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700/70">
          <div className="text-[11px] text-slate-500 font-semibold flex items-center gap-1"><Clock className="w-3 h-3" /> Time Taken</div>
          <div className="text-lg font-bold">{timeMin} min</div>
        </div>
      </div>

      {/* Why Failed / Root Cause Analysis */}
      {!report.passed && report.failure_reasons && report.failure_reasons.length > 0 && (
        <div className="rounded-2xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 p-4 space-y-2">
          <div className="flex items-center gap-2 text-sm font-bold text-rose-800 dark:text-rose-300">
            <AlertCircle className="w-4 h-4 shrink-0" /> Why You Did Not Pass — Root Cause Analysis
          </div>
          <ul className="list-disc pl-5 text-xs space-y-1 text-rose-900 dark:text-rose-200 leading-relaxed">
            {report.failure_reasons.map((reason, idx) => (
              <li key={idx}>{reason}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Cohort Benchmark */}
      {report.cohort_stats && report.cohort_stats.total_candidates > 0 && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/60 p-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div>
            <span className="text-slate-500 block">Your Score</span>
            <strong className="text-sm">{report.percentage}%</strong>
          </div>
          <div>
            <span className="text-slate-500 block">Batch Average</span>
            <strong className="text-sm">{report.cohort_stats.cohort_average_percentage}%</strong>
          </div>
          <div>
            <span className="text-slate-500 block">Highest Score</span>
            <strong className="text-sm text-emerald-600">{report.cohort_stats.cohort_highest_percentage}%</strong>
          </div>
          <div>
            <span className="text-slate-500 block">Batch Pass Rate</span>
            <strong className="text-sm">{report.cohort_stats.cohort_pass_rate}%</strong>
          </div>
        </div>
      )}

      {/* Section-Wise Breakdown */}
      {report.section_breakdown && report.section_breakdown.length > 0 && (
        <div>
          <h2 className="text-sm font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300 mb-3 flex items-center gap-1.5">
            <BarChart3 className="w-4 h-4 text-indigo-500" /> Section-Wise Performance
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {report.section_breakdown.map((sec) => (
              <div key={sec.section} className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700/70 text-xs space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-slate-800 dark:text-slate-100">{sec.label}</span>
                  {sec.percentage !== null && (
                    <span className={`font-bold ${sec.percentage >= 60 ? 'text-emerald-600' : sec.percentage >= 40 ? 'text-amber-600' : 'text-rose-500'}`}>
                      {sec.percentage}%
                    </span>
                  )}
                </div>
                <div className="text-base font-bold">
                  {sec.obtained} {sec.total !== null ? `/ ${sec.total} marks` : 'marks'}
                </div>
                {typeof sec.questions === 'number' && (
                  <div className="text-[11px] text-slate-500">
                    {sec.questions} Qs • {sec.correct ?? 0} correct • {sec.incorrect ?? 0} wrong • {sec.unanswered ?? 0} skipped
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Weak Areas & Strong Areas */}
      {((report.weak_areas && report.weak_areas.length > 0) || (report.strong_areas && report.strong_areas.length > 0)) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {report.weak_areas && report.weak_areas.length > 0 && (
            <div className="rounded-2xl bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 p-4 space-y-2.5">
              <h3 className="text-xs font-bold uppercase tracking-wide text-amber-800 dark:text-amber-300 flex items-center gap-1.5">
                <Target className="w-4 h-4" /> Weak Areas Requiring Focus (&lt; 60%)
              </h3>
              <div className="space-y-2">
                {report.weak_areas.map((w) => (
                  <div key={w.topic} className="rounded-xl bg-white/80 dark:bg-slate-900/80 border border-amber-200/80 dark:border-amber-800/60 p-2.5 text-xs space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-slate-900 dark:text-white">{w.topic}</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${w.priority === 'Critical' ? 'bg-rose-100 text-rose-700' : 'bg-amber-100 text-amber-800'}`}>
                        {w.priority} • {w.percentage}%
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Scored {w.obtained}/{w.total} ({w.marks_lost} marks lost)
                    </div>
                    <p className="text-[11px] text-amber-900 dark:text-amber-200">{w.action_tip}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {report.strong_areas && report.strong_areas.length > 0 && (
            <div className="rounded-2xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 p-4 space-y-2.5">
              <h3 className="text-xs font-bold uppercase tracking-wide text-emerald-800 dark:text-emerald-300 flex items-center gap-1.5">
                <TrendingUp className="w-4 h-4" /> Mastered Strong Areas (&ge; 75%)
              </h3>
              <div className="space-y-2">
                {report.strong_areas.map((s) => (
                  <div key={s.topic} className="rounded-xl bg-white/80 dark:bg-slate-900/80 border border-emerald-200/80 dark:border-emerald-800/60 p-2.5 text-xs flex items-center justify-between">
                    <div>
                      <span className="font-bold text-slate-900 dark:text-white">{s.topic}</span>
                      <div className="text-[11px] text-slate-500">{s.obtained} / {s.total} marks</div>
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[11px] font-bold">{s.percentage}%</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Topic-Wise Performance */}
      <div>
        <h2 className="text-sm font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300 mb-3">
          Topic-Wise Mastery
        </h2>
        <div className="space-y-2.5">
          {topicRows.map((tb) => {
            const barColor =
              tb.percentage >= 75 ? 'bg-emerald-500' : tb.percentage >= 60 ? 'bg-indigo-600' : tb.percentage >= 40 ? 'bg-amber-500' : 'bg-rose-500';
            return (
              <div key={tb.topic}>
                <div className="flex justify-between text-xs font-medium mb-1">
                  <span>{tb.topic}</span>
                  <span>{tb.obtained} / {tb.total} ({tb.percentage}%)</span>
                </div>
                <div className="w-full h-2.5 rounded-full bg-slate-100 dark:bg-slate-800">
                  <div className={`h-full rounded-full ${barColor}`} style={{ width: `${Math.min(100, tb.percentage)}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Difficulty Breakdown */}
      {diffRows.length > 0 && (
        <div>
          <h2 className="text-sm font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300 mb-3">
            Difficulty Breakdown
          </h2>
          <div className="grid grid-cols-3 gap-3">
            {diffRows.map((dd: any) => (
              <div key={dd.difficulty} className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800 text-xs">
                <div className="capitalize font-semibold">{dd.difficulty}</div>
                <div className="text-lg font-bold mt-1">{dd.percentage}%</div>
                <div className="text-slate-500">{dd.obtained} / {dd.total} ({dd.questions} Qs)</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Proctoring & Integrity Summary */}
      {report.proctoring_summary && (
        <div className={`rounded-2xl border p-4 text-xs flex flex-wrap items-center justify-between gap-3 ${report.proctoring_summary.flagged_for_review ? 'bg-rose-50/50 border-rose-200 dark:bg-rose-950/30 dark:border-rose-800' : 'bg-slate-50 border-slate-200 dark:bg-slate-800/50 dark:border-slate-700'}`}>
          <div className="flex items-center gap-2">
            {report.proctoring_summary.flagged_for_review ? (
              <ShieldAlert className="w-4 h-4 text-rose-500 shrink-0" />
            ) : (
              <ShieldCheck className="w-4 h-4 text-emerald-500 shrink-0" />
            )}
            <div>
              <span className="font-bold">Session Integrity: </span>
              <span>
                Tab Switches {report.proctoring_summary.tab_switch_count}/{report.proctoring_summary.max_tab_switches} • Warnings {report.proctoring_summary.warning_count}/{report.proctoring_summary.warning_threshold} • Status: {report.proctoring_summary.submission_status}
              </span>
              {report.proctoring_summary.termination_reason && (
                <div className="text-rose-600 dark:text-rose-300 font-semibold mt-0.5">
                  {report.proctoring_summary.termination_reason}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* AI Insights / Suggestions */}
      {report.ai_insights && (Array.isArray(report.ai_insights) ? report.ai_insights.length > 0 : Boolean(report.ai_insights)) && (
        <div className="rounded-xl bg-indigo-50 dark:bg-indigo-950/50 border border-indigo-200 dark:border-indigo-900 p-4 text-xs space-y-1">
          <p className="font-bold text-indigo-700 dark:text-indigo-300 flex items-center gap-1.5">
            <Sparkles className="w-4 h-4" /> Performance Insights &amp; Study Recommendations
          </p>
          {Array.isArray(report.ai_insights) ? (
            <ul className="list-disc pl-4 space-y-1 text-slate-700 dark:text-slate-300">
              {report.ai_insights.map((tip: string, idx: number) => <li key={idx}>{tip}</li>)}
            </ul>
          ) : (
            <p className="text-slate-700 dark:text-slate-300 whitespace-pre-line leading-relaxed">{report.ai_insights}</p>
          )}
        </div>
      )}

      {/* Question-by-Question Audit */}
      {report.question_review && report.question_review.length > 0 && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
              Question-by-Question Review ({filteredQuestions.length})
            </h2>
            <div className="flex gap-1.5 text-xs">
              {(
                [
                  { id: 'all', label: 'All Questions' },
                  { id: 'missed', label: 'Incorrect / Skipped' },
                  { id: 'weak', label: 'Weak Areas' },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setReviewFilter(tab.id)}
                  className={`rounded-lg px-2.5 py-1 font-semibold transition ${
                    reviewFilter === tab.id
                      ? 'bg-indigo-600 text-white'
                      : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2.5 max-h-96 overflow-y-auto pr-1">
            {filteredQuestions.map((qr) => {
              const badgeCls =
                qr.status === 'correct'
                  ? 'bg-emerald-100 text-emerald-700'
                  : qr.status === 'partial'
                  ? 'bg-amber-100 text-amber-800'
                  : qr.status === 'unanswered'
                  ? 'bg-slate-200 text-slate-700'
                  : 'bg-rose-100 text-rose-700';
              return (
                <div key={qr.question_id} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-bold">Q{qr.question_order}</span>
                      <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300 uppercase text-[10px] font-semibold">
                        {qr.question_type.replace('_', ' ')}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[10px] font-medium">
                        {qr.topic} • {qr.difficulty}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold capitalize ${badgeCls}`}>
                        {qr.status === 'correct' ? <CheckCircle2 className="w-3 h-3" /> : qr.status === 'incorrect' ? <XCircle className="w-3 h-3" /> : <AlertTriangle className="w-3 h-3" />}
                        {qr.status}
                      </span>
                      <span className="font-mono font-bold">{qr.marks_awarded} / {qr.max_marks}</span>
                    </div>
                  </div>
                  <p className="text-slate-800 dark:text-slate-200 font-medium">{qr.question_text}</p>
                  {qr.question_type === 'coding' ? (
                    <div className="text-[11px] text-slate-500">
                      Test Cases Passed: <strong>{qr.coding_passed_tests ?? 0} / {qr.coding_total_tests ?? 0}</strong>
                      {qr.coding_error_types && qr.coding_error_types.length > 0 && (
                        <span className="ml-2 text-rose-500">• Issues: {qr.coding_error_types.join(', ')}</span>
                      )}
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
                      <div className="rounded-lg bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5">
                        <span className="text-slate-500">Your Answer: </span>
                        <span className="font-semibold">{qr.selected_option || 'Unanswered'}</span>
                      </div>
                      <div className="rounded-lg bg-emerald-50/70 dark:bg-emerald-950/30 px-2.5 py-1.5">
                        <span className="text-emerald-700 dark:text-emerald-300">Correct Answer: </span>
                        <span className="font-semibold">{qr.correct_answer || '—'}</span>
                      </div>
                    </div>
                  )}
                  {qr.explanation && (
                    <p className="text-[11px] text-slate-500 italic">Explanation: {qr.explanation}</p>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
