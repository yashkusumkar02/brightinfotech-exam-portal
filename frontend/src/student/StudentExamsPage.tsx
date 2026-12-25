import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Calendar, CheckCircle2, Clock, FileCheck2, KeyRound, Play, ShieldCheck } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface ExamCard {
  id: string;
  title: string;
  description?: string | null;
  course_name: string;
  syllabus_topics?: string[];
  exam_date: string;
  start_time: string;
  end_time: string;
  latest_start_time?: string | null;
  duration_minutes: number;
  total_marks: number;
  total_questions: number;
  status: string;
  results_released: boolean;
  latest_attempt_id?: string | null;
  latest_attempt_status: string;
  submitted_at?: string | null;
  student_status?: string;
  display_status?: string;
  evaluation_status?: string;
  submission_status?: string;
  obtained_marks?: number | null;
  percentage?: number | null;
  passed?: boolean | null;
  can_start: boolean;
}

interface DashboardResponse {
  student: {
    id: string;
    student_code: string;
    username: string;
    full_name: string;
    email: string;
    batches: { id: string; name: string }[];
  };
  upcoming_exams: ExamCard[];
  available_exams: ExamCard[];
  completed_exams: ExamCard[];
  results: any[];
}

export const StudentExamsPage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<'all' | 'live' | 'upcoming' | 'completed'>('all');

  useEffect(() => {
    apiRequest<DashboardResponse>('/student/dashboard')
      .then(setData)
      .catch((err) => showToast(err.message || 'Failed to load examinations', 'error'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingSpinner label="Loading examinations..." />;
  if (!data) return null;

  const liveCount = (data.available_exams || []).length;
  const upcomingCount = (data.upcoming_exams || []).length;
  const completedCount = (data.completed_exams || []).length;

  const renderExamCard = (exam: ExamCard, isActiveSection: boolean) => {
    const statusLabel =
      exam.display_status ||
      (exam.status === 'live' || exam.status === 'active'
        ? 'Live'
        : exam.status === 'published'
        ? 'Published'
        : exam.status === 'scheduled'
        ? 'Scheduled'
        : 'Completed');

    const badgeClass =
      exam.student_status === 'results_released'
        ? 'bg-emerald-100 text-emerald-700'
        : exam.student_status === 'completed'
        ? 'bg-orange-100 text-orange-700'
        : exam.student_status === 'in_progress'
        ? 'bg-amber-100 text-amber-800'
        : exam.student_status === 'revoked' || exam.student_status === 'missed'
        ? 'bg-rose-100 text-rose-700'
        : exam.status === 'live' || exam.status === 'active'
        ? 'bg-emerald-100 text-emerald-700'
        : 'bg-neutral-100 text-neutral-700';

    return (
      <div
        key={exam.id}
        className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm flex flex-col justify-between gap-4 hover:border-orange-300 transition"
      >
        <div className="space-y-2.5">
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-bold text-neutral-900 text-base leading-snug">{exam.title}</h3>
            <span className={`shrink-0 px-2.5 py-0.5 rounded-full text-xs font-semibold ${badgeClass}`}>
              {statusLabel}
            </span>
          </div>
          <p className="text-xs text-neutral-500">
            {exam.course_name} • {exam.total_questions} Questions • {exam.total_marks} Marks
          </p>

          {(exam.syllabus_topics || []).length > 0 && (
            <div className="flex flex-wrap gap-1">
              {(exam.syllabus_topics || []).slice(0, 4).map((topic, idx) => (
                <span key={idx} className="px-2 py-0.5 rounded-md bg-orange-50 text-orange-700 text-[11px] font-medium">
                  {topic}
                </span>
              ))}
            </div>
          )}

          <div className="flex flex-wrap gap-3 text-xs text-neutral-600 pt-1">
            <span className="inline-flex items-center gap-1">
              <Calendar className="w-3.5 h-3.5 text-orange-600" /> {exam.exam_date} ({exam.start_time.slice(0, 5)}–{exam.end_time.slice(0, 5)} IST)
            </span>
            <span className="inline-flex items-center gap-1">
              <Clock className="w-3.5 h-3.5 text-orange-600" /> {exam.duration_minutes} min
            </span>
          </div>

          {!isActiveSection && (exam.student_status === 'completed' || exam.student_status === 'results_released') && (
            <div className="rounded-xl bg-neutral-50 border border-neutral-200 px-3 py-2 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-neutral-500">Submission Status</span>
                <span className="font-semibold text-emerald-700">{exam.submission_status || 'Submitted'}</span>
              </div>
              {exam.submitted_at && (
                <div className="flex items-center justify-between">
                  <span className="text-neutral-500">Submitted At</span>
                  <span className="font-medium text-neutral-700">{new Date(exam.submitted_at).toLocaleString()}</span>
                </div>
              )}
              <div className="flex items-center justify-between">
                <span className="text-neutral-500">Evaluation</span>
                <span className="font-semibold text-orange-700">
                  {exam.results_released && exam.obtained_marks != null
                    ? `${exam.obtained_marks} / ${exam.total_marks} (${exam.percentage}%)`
                    : 'Evaluation Pending'}
                </span>
              </div>
            </div>
          )}
        </div>

        {isActiveSection && exam.can_start ? (
          <button
            onClick={() => navigate(`/student/exams/${exam.id}`)}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white py-2.5 text-xs font-semibold transition shadow-sm"
          >
            {exam.latest_attempt_status === 'in_progress' ? <Play className="w-3.5 h-3.5" /> : <KeyRound className="w-3.5 h-3.5" />}
            {exam.latest_attempt_status === 'in_progress' ? 'Resume Examination' : 'Start Examination'}
          </button>
        ) : exam.results_released && exam.latest_attempt_id ? (
          <button
            onClick={() => navigate(`/student/results/${exam.latest_attempt_id}`)}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white py-2.5 text-xs font-semibold transition"
          >
            View Released Result
          </button>
        ) : (
          <div className="text-xs text-neutral-500 font-medium flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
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
    <div className="space-y-6">
      {/* Header */}
      <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-orange-600">
            <FileCheck2 className="w-3.5 h-3.5" /> Assessment Portal
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">Examinations</h1>
          <p className="text-sm text-neutral-500 mt-0.5">
            Enter your instructor-assigned access code to verify identity and launch proctored assessments.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              { id: 'all', label: `All (${liveCount + upcomingCount + completedCount})` },
              { id: 'live', label: `Available (${liveCount})` },
              { id: 'upcoming', label: `Upcoming (${upcomingCount})` },
              { id: 'completed', label: `Completed (${completedCount})` },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              onClick={() => setTab(item.id)}
              className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition ${
                tab === item.id
                  ? 'bg-orange-600 text-white shadow-sm'
                  : 'bg-neutral-100 text-neutral-700 hover:bg-neutral-200'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {/* Exam Instructions Quick Box */}
      <div className="rounded-2xl bg-orange-50/70 border border-orange-200 px-5 py-3.5 flex flex-wrap items-center gap-4 text-xs text-neutral-700">
        <span className="inline-flex items-center gap-1.5 font-semibold text-orange-700">
          <ShieldCheck className="w-4 h-4" /> Exam Rules:
        </span>
        <span>• Keep your unique exam access code ready</span>
        <span>• Full-screen and tab-switch monitoring apply during exams</span>
        <span>• Coding tasks save automatically on submit &amp; navigation</span>
      </div>

      {(tab === 'all' || tab === 'live') && (
        <section className="space-y-3">
          <h2 className="text-base font-bold text-neutral-900">Available Examinations</h2>
          {liveCount === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-8 text-center text-sm text-neutral-500">
              No live examinations available right now.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {data.available_exams.map((ex) => renderExamCard(ex, true))}
            </div>
          )}
        </section>
      )}

      {(tab === 'all' || tab === 'upcoming') && (
        <section className="space-y-3">
          <h2 className="text-base font-bold text-neutral-900">Upcoming Examinations</h2>
          {upcomingCount === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-8 text-center text-sm text-neutral-500">
              No upcoming scheduled examinations.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {data.upcoming_exams.map((ex) => renderExamCard(ex, true))}
            </div>
          )}
        </section>
      )}

      {(tab === 'all' || tab === 'completed') && (
        <section className="space-y-3">
          <h2 className="text-base font-bold text-neutral-900">Completed Examinations</h2>
          {completedCount === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-8 text-center text-sm text-neutral-500">
              You have not completed any examinations yet.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {data.completed_exams.map((ex) => renderExamCard(ex, false))}
            </div>
          )}
        </section>
      )}
    </div>
  );
};
