import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Award, Calendar, Clock, FileDown, PlayCircle, User } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadPdfWithAuth } from '../services/api';

interface DashboardData {
  student: {
    id: string;
    student_code: string;
    username: string;
    email: string;
    full_name: string;
    batches: { id: string; name: string }[];
  };
  available_exams: any[];
  upcoming_exams: any[];
  completed_exams: any[];
  results: any[];
}

export const StudentDashboardPage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest<DashboardData>('/student/dashboard')
      .then(setData)
      .catch((err) => showToast(err.message || 'Failed to load dashboard', 'error'))
      .finally(() => setLoading(false));
  }, [showToast]);

  if (loading) return <LoadingSpinner label="Loading your examinations..." />;
  if (!data) return null;

  const formatSubmissionDateTime = (iso?: string | null) => {
    if (!iso) return 'Recorded';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(undefined, {
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  };

  const resolveCardBadge = (exam: any, isCompletedSection: boolean) => {
    if (isCompletedSection) {
      if (exam.student_status === 'results_released' || exam.results_released) {
        return { label: 'Results Released', cls: 'bg-indigo-500/15 text-indigo-300 border border-indigo-500/30' };
      }
      if (exam.student_status === 'missed') {
        return { label: 'Window Closed', cls: 'bg-slate-700 text-slate-300' };
      }
      if (exam.student_status === 'revoked') {
        return { label: 'Revoked', cls: 'bg-rose-500/15 text-rose-300 border border-rose-500/30' };
      }
      return { label: 'Completed', cls: 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30' };
    }
    if (exam.student_status === 'in_progress' || exam.attempt_status === 'in_progress') {
      return { label: 'In Progress', cls: 'bg-amber-500/15 text-amber-300 border border-amber-500/30' };
    }
    if (exam.status === 'live' || exam.status === 'active') {
      return { label: 'Live', cls: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' };
    }
    if (exam.status === 'scheduled') {
      return { label: 'Scheduled', cls: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300' };
    }
    return { label: exam.display_status || exam.status, cls: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300' };
  };

  const renderExamCard = (exam: any, canStart: boolean) => {
    const isCompletedCard = !canStart;
    const badge = resolveCardBadge(exam, isCompletedCard);
    return (
    <div
      key={exam.id}
      className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 shadow-sm hover:shadow-md hover:-translate-y-0.5 hover:border-indigo-300 dark:hover:border-indigo-700 transition-all duration-200 flex flex-col justify-between gap-4"
    >
      <div>
        <div className="flex items-start justify-between gap-2">
          <h3 className="font-bold text-base text-slate-900 dark:text-white">{exam.title}</h3>
          <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold shrink-0 ${badge.cls}`}>
            {badge.label}
          </span>
        </div>
        <p className="text-xs text-slate-500 mt-1">{exam.course_name}</p>
        <div className="mt-3 space-y-1 text-xs text-slate-600 dark:text-slate-300">
          <div className="flex items-center gap-1.5">
            <Calendar className="w-3.5 h-3.5 text-indigo-500" />
            {exam.exam_date} • {String(exam.start_time || '').slice(0, 5)} – {String(exam.end_time || '').slice(0, 5)} IST
          </div>
          <div className="flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5 text-indigo-500" />
            {exam.duration_minutes} Minutes • {exam.total_marks} Marks
          </div>
        </div>

        {isCompletedCard && (exam.attempt_status === 'submitted' || exam.attempt_status === 'auto_submitted') && (
          <div className="mt-3 rounded-xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700/80 p-3 space-y-1.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="text-slate-500 dark:text-slate-400">Submission Status:</span>
              <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                {exam.submission_status || (exam.attempt_status === 'auto_submitted' ? 'Auto Submitted' : 'Submitted')}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-slate-500 dark:text-slate-400">Submitted At:</span>
              <span className="font-medium text-slate-700 dark:text-slate-200">
                {formatSubmissionDateTime(exam.submitted_at)}
              </span>
            </div>
            {exam.results_released && exam.obtained_marks !== undefined ? (
              <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-200 dark:border-slate-700">
                <span className="text-slate-500 dark:text-slate-400">Result:</span>
                <span className={`font-bold ${exam.passed ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-500'}`}>
                  {exam.obtained_marks} / {exam.total_marks} ({exam.percentage}%) • {exam.passed ? 'Passed' : 'Needs Improvement'}
                </span>
              </div>
            ) : (
              <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-200 dark:border-slate-700">
                <span className="text-slate-500 dark:text-slate-400">Evaluation:</span>
                <span className="font-semibold text-amber-600 dark:text-amber-400">
                  {exam.evaluation_status === 'pending'
                    ? 'Evaluation Pending'
                    : 'Evaluation Pending Release'}
                </span>
              </div>
            )}
          </div>
        )}
      </div>

      {canStart ? (
        <button
          onClick={() =>
            (exam.attempt_status === 'in_progress' || exam.latest_attempt_status === 'in_progress') && exam.latest_attempt_id
              ? navigate(`/student/attempts/${exam.latest_attempt_id}`)
              : navigate(`/student/exams/${exam.id}`)
          }
          className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white py-2 text-sm font-semibold transition"
        >
          <PlayCircle className="w-4 h-4" />
          {exam.attempt_status === 'in_progress' || exam.latest_attempt_status === 'in_progress'
            ? 'Resume Examination'
            : 'Start Examination'}
        </button>
      ) : exam.results_released && exam.latest_attempt_id ? (
        <button
          onClick={() => navigate(`/student/results/${exam.latest_attempt_id}`)}
          className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white py-2 text-xs font-semibold transition"
        >
          View Released Result
        </button>
      ) : (
        <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">
          {exam.student_status === 'missed'
            ? 'Exam window closed without submission'
            : exam.student_status === 'revoked'
            ? 'Attempt revoked by administrator'
            : 'Completed • Submitted and saved securely'}
        </div>
      )}
    </div>
    );
  };

  return (
    <div className="space-y-8">
      {/* Student Profile Card */}
      <div className="rounded-2xl bg-gradient-to-r from-navy-900 to-indigo-700 text-white p-6 shadow-md flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-white/15 flex items-center justify-center">
            <User className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold">{data.student.full_name}</h1>
            <p className="text-xs text-indigo-200">
              Student ID: <span className="font-mono font-semibold">{data.student.student_code}</span> • {data.student.email}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {(data.student?.batches || []).map((b) => (
            <span key={b.id} className="px-3 py-1 rounded-full bg-white/15 text-xs font-semibold">
              Batch: {b.name}
            </span>
          ))}
        </div>
      </div>

      {/* Available Exams */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold">Available Examinations</h2>
        {(data.available_exams || []).length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-500">
            No live examinations available right now.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(data.available_exams || []).map((ex) => renderExamCard(ex, true))}
          </div>
        )}
      </section>

      {/* Upcoming Exams */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold">Upcoming Examinations</h2>
        {(data.upcoming_exams || []).length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-6 text-center text-sm text-slate-500">
            No upcoming scheduled examinations.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(data.upcoming_exams || []).map((ex) => renderExamCard(ex, true))}
          </div>
        )}
      </section>

      {/* Released Results */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold flex items-center gap-2">
          <Award className="w-5 h-5 text-indigo-600" /> Previous Results
        </h2>
        {(data.results || []).length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-6 text-center text-sm text-slate-500">
            Results will appear here once released by your instructor.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(data.results || []).map((r) => (
              <div key={r.report_id} className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 shadow-sm flex items-center justify-between gap-4">
                <div>
                  <h3 className="font-bold text-slate-900 dark:text-white">{r.exam_title}</h3>
                  <p className="text-sm font-semibold text-indigo-600 mt-1">
                    {r.obtained_marks} / {r.total_marks} ({r.percentage}%)
                  </p>
                  <span className={`inline-block mt-1 px-2 py-0.5 rounded-full text-xs font-semibold ${r.passed ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'}`}>
                    {r.passed ? 'Passed' : 'Needs Improvement'}
                  </span>
                </div>
                <div className="flex flex-col gap-2">
                  <button
                    onClick={() => navigate(`/student/results/${r.attempt_id}`)}
                    className="rounded-xl bg-indigo-600 text-white px-3 py-1.5 text-xs font-semibold"
                  >
                    View Report
                  </button>
                  <button
                    onClick={() => downloadPdfWithAuth(`/student/results/${r.attempt_id}/pdf`, `Result_${data.student.student_code}.pdf`)}
                    className="inline-flex items-center justify-center gap-1 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-medium"
                  >
                    <FileDown className="w-3.5 h-3.5" /> PDF
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Completed Exams */}
      {(data.completed_exams || []).length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold">Completed Examinations</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(data.completed_exams || []).map((ex) => renderExamCard(ex, false))}
          </div>
        </section>
      )}
    </div>
  );
};
