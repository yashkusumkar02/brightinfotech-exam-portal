import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Award,
  BookOpen,
  Calendar,
  CheckCircle2,
  Clock,
  Code2,
  Database,
  Eye,
  FileCheck2,
  FileDown,
  Sparkles,
  Terminal,
  User,
} from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadPdfWithAuth } from '../services/api';
import { DataAnalyticsAccessInfo } from '../types';

interface ExamCard {
  id: string;
  title: string;
  description?: string | null;
  course_name: string;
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
    data_analytics_access?: DataAnalyticsAccessInfo;
  };
  data_analytics_access?: DataAnalyticsAccessInfo;
  upcoming_exams: ExamCard[];
  available_exams: ExamCard[];
  completed_exams: ExamCard[];
  results: {
    report_id: string;
    attempt_id: string;
    exam_id: string;
    exam_title: string;
    obtained_marks: number;
    total_marks: number;
    percentage: number;
    passed: boolean;
    generated_at: string;
  }[];
}

interface VisualizationHistoryItem {
  id: string;
  title: string;
  template_id?: string | null;
  source_code_preview: string;
  concept_tags: string[];
  status: string;
  total_steps: number;
  execution_time_ms: number;
  created_at?: string | null;
}

interface ProfileSummary {
  exam_stats: {
    total_attempts: number;
    completed_exams: number;
    average_score: number;
  };
  visualization_stats: {
    total_sessions: number;
    total_steps_traced: number;
    top_concepts: { concept: string; count: number }[];
  };
}

export const StudentDashboardPage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [vizHistory, setVizHistory] = useState<VisualizationHistoryItem[]>([]);
  const [profileSummary, setProfileSummary] = useState<ProfileSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiRequest<DashboardResponse>('/student/dashboard'),
      apiRequest<VisualizationHistoryItem[]>('/student/visualizer/history?limit=4').catch(() => []),
      apiRequest<ProfileSummary>('/student/profile').catch(() => null),
    ])
      .then(([dash, history, prof]) => {
        setData(dash);
        setVizHistory(Array.isArray(history) ? history : []);
        setProfileSummary(prof);
        const serverHasDa = Boolean(dash?.data_analytics_access?.has_access ?? dash?.student?.data_analytics_access?.has_access);
        if (user && Boolean(user.data_analytics_access?.has_access) !== serverHasDa) {
          refreshUser();
        }
      })
      .catch((err) => showToast(err.message || 'Failed to load dashboard', 'error'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingSpinner label="Loading DRISHTI workspace..." />;
  if (!data) return null;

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
        <div className="space-y-2">
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-bold text-neutral-900">{exam.title}</h3>
            <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${badgeClass}`}>
              {statusLabel}
            </span>
          </div>
          <p className="text-xs text-neutral-500">
            {exam.course_name} • {exam.total_questions} Qs • {exam.total_marks} Marks
          </p>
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
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white py-2 text-xs font-semibold transition"
          >
            {exam.latest_attempt_status === 'in_progress' ? 'Resume Examination' : 'Start Examination'}
          </button>
        ) : exam.results_released && exam.latest_attempt_id ? (
          <button
            onClick={() => navigate(`/student/results/${exam.latest_attempt_id}`)}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white py-2 text-xs font-semibold transition"
          >
            View Released Result
          </button>
        ) : (
          <div className="text-xs text-neutral-500 font-medium">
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

  const completedExamsCount = profileSummary?.exam_stats?.completed_exams ?? (data.completed_exams || []).length;
  const upcomingExamsCount = (data.upcoming_exams || []).length + (data.available_exams || []).length;
  const vizSessionCount = profileSummary?.visualization_stats?.total_sessions ?? vizHistory.length;
  const avgScore = profileSummary?.exam_stats?.average_score ?? 0;

  return (
    <div className="space-y-6">
      {/* Personalized Welcome Banner */}
      <div className="rounded-2xl bg-neutral-900 text-white p-6 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-orange-600 text-white flex items-center justify-center shadow-sm">
            <User className="w-6 h-6" />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-orange-400">
              DRISHTI – Interactive Coding &amp; Learning Platform
            </p>
            <h1 className="text-xl font-bold">{data.student.full_name}</h1>
            <p className="text-xs text-neutral-300 mt-0.5">
              Student ID: <span className="font-mono font-semibold text-white">{data.student.student_code}</span> • {data.student.email}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {(data.student?.batches || []).map((b) => (
            <span key={b.id} className="px-3 py-1 rounded-full bg-white/10 border border-white/15 text-xs font-semibold">
              Batch: {b.name}
            </span>
          ))}
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-neutral-500">Available / Upcoming Exams</div>
          <div className="text-2xl font-bold text-neutral-900 mt-1">{upcomingExamsCount}</div>
        </div>
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-neutral-500">Completed Exams</div>
          <div className="text-2xl font-bold text-neutral-900 mt-1">{completedExamsCount}</div>
        </div>
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-neutral-500">Average Exam Score</div>
          <div className="text-2xl font-bold text-orange-600 mt-1">{avgScore}%</div>
        </div>
        <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-neutral-500">Code Visualizations</div>
          <div className="text-2xl font-bold text-neutral-900 mt-1">{vizSessionCount}</div>
        </div>
      </div>

      {/* Core Independent Modules (Data Analytics appears ONLY when enabled for the student's batch/grant) */}
      <div
        className={`grid grid-cols-1 md:grid-cols-2 ${
          data.data_analytics_access?.has_access ? 'xl:grid-cols-4' : 'lg:grid-cols-3'
        } gap-5`}
      >
        <div className="rounded-2xl bg-white border border-neutral-200 hover:border-orange-300 p-6 shadow-sm flex flex-col justify-between gap-4 transition">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-orange-50 text-orange-700 text-xs font-semibold">
              <Eye className="w-3.5 h-3.5" /> Module 1 • Visualize
            </div>
            <h2 className="text-lg font-bold text-neutral-900">1. Code Visualizer</h2>
            <p className="text-sm text-neutral-600">
              Explore Python execution step by step. Inspect variables, loops, functions, memory flow, and interactive diagrams.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => navigate('/student/visualizer')}
              className="inline-flex items-center gap-2 rounded-xl bg-[#F06418] hover:bg-orange-700 text-white px-4 py-2.5 text-xs font-semibold shadow-sm transition"
            >
              <Eye className="w-4 h-4" /> Launch Code Visualizer <ArrowRight className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={() => navigate('/student/resources')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-200 hover:bg-neutral-50 px-3 py-2.5 text-xs font-semibold text-neutral-700 transition"
            >
              <BookOpen className="w-4 h-4 text-orange-600" /> Templates
            </button>
          </div>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 hover:border-orange-300 p-6 shadow-sm flex flex-col justify-between gap-4 transition">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-orange-50 text-orange-700 text-xs font-semibold">
              <Terminal className="w-3.5 h-3.5" /> Module 2 • Practice
            </div>
            <h2 className="text-lg font-bold text-neutral-900">2. Practice Arena</h2>
            <p className="text-sm text-neutral-600">
              Solve instructor-assigned coding challenges, write Python programs, run custom inputs, and test solutions.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => navigate('/student/practice')}
              className="inline-flex items-center gap-2 rounded-xl bg-[#F06418] hover:bg-orange-700 text-white px-4 py-2.5 text-xs font-semibold shadow-sm transition"
            >
              <Code2 className="w-4 h-4" /> Open Practice Arena <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 hover:border-orange-300 p-6 shadow-sm flex flex-col justify-between gap-4 transition">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-neutral-100 text-neutral-800 text-xs font-semibold">
              <FileCheck2 className="w-3.5 h-3.5 text-orange-600" /> Module 3 • Examine
            </div>
            <h2 className="text-lg font-bold text-neutral-900">3. Examinations &amp; Results</h2>
            <p className="text-sm text-neutral-600">
              Attempt structured programming assessments with your access code and track performance through detailed results.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => navigate('/student/exams')}
              className="inline-flex items-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-4 py-2.5 text-xs font-semibold shadow-sm transition"
            >
              <FileCheck2 className="w-4 h-4" /> Go to Examinations <ArrowRight className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={() => navigate('/student/results')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-200 hover:bg-neutral-50 px-3 py-2.5 text-xs font-semibold text-neutral-700 transition"
            >
              <Award className="w-4 h-4 text-orange-600" /> Results ({(data.results || []).length})
            </button>
          </div>
        </div>

        {data.data_analytics_access?.has_access && (
          <div className="rounded-2xl bg-white border border-orange-200 hover:border-orange-400 p-6 shadow-sm flex flex-col justify-between gap-4 transition">
            <div className="space-y-2">
              <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-orange-50 text-orange-700 text-xs font-semibold">
                <Database className="w-3.5 h-3.5" /> Module 4 • Data Analytics
              </div>
              <h2 className="text-lg font-bold text-neutral-900">Data Analytics Practice</h2>
              <p className="text-sm text-neutral-600">
                Learn Python arrays, NumPy, Pandas tables, and visual charts step by step with guided exercises.
              </p>
              {(data.data_analytics_access.enabled_libraries || []).length > 0 && (
                <div className="flex flex-wrap gap-1 pt-1">
                  {data.data_analytics_access.enabled_libraries.map((lib) => (
                    <span key={lib} className="px-2 py-0.5 rounded-md bg-orange-50 text-orange-700 text-[10px] font-bold uppercase">
                      {lib.replace('_', ' ')}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => navigate('/student/data-analytics')}
                className="inline-flex items-center gap-2 rounded-xl bg-[#F06418] hover:bg-orange-700 text-white px-4 py-2.5 text-xs font-semibold shadow-sm transition"
              >
                <Database className="w-4 h-4" /> Open Data Analytics <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Available Exams */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-neutral-900">Available Examinations</h2>
          <button
            onClick={() => navigate('/student/exams')}
            className="text-xs font-semibold text-orange-600 hover:text-orange-700"
          >
            View All Exams →
          </button>
        </div>
        {(data.available_exams || []).length === 0 ? (
          <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-8 text-center text-sm text-neutral-500">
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
        <h2 className="text-lg font-bold text-neutral-900">Upcoming Examinations</h2>
        {(data.upcoming_exams || []).length === 0 ? (
          <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-6 text-center text-sm text-neutral-500">
            No upcoming scheduled examinations.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(data.upcoming_exams || []).map((ex) => renderExamCard(ex, true))}
          </div>
        )}
      </section>

      {/* Recently Visualized Programs + Learning Progress */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
              <Eye className="w-4 h-4 text-orange-600" /> Recently Visualized Programs
            </h2>
            <button onClick={() => navigate('/student/visualizer')} className="text-xs font-semibold text-orange-600">
              Open Visualizer
            </button>
          </div>
          {vizHistory.length === 0 ? (
            <p className="text-xs text-neutral-500 py-4">
              Run any Python snippet in the Code Visualizer to save execution sessions here.
            </p>
          ) : (
            <div className="space-y-2">
              {vizHistory.map((item) => (
                <div
                  key={item.id}
                  className="rounded-xl border border-neutral-200 bg-neutral-50 p-3 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-neutral-900 truncate">{item.title}</div>
                    <div className="text-[11px] font-mono text-neutral-500 truncate mt-0.5">
                      {item.source_code_preview}
                    </div>
                  </div>
                  <span className="shrink-0 px-2 py-0.5 rounded-full bg-orange-100 text-orange-700 text-[11px] font-semibold">
                    {item.total_steps} steps
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-3">
          <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-orange-600" /> Learning Progress
          </h2>
          {!profileSummary?.visualization_stats?.top_concepts?.length ? (
            <p className="text-xs text-neutral-500 py-4">
              Concepts you visualize (loops, recursion, conditionals, data structures) will track here automatically.
            </p>
          ) : (
            <div className="space-y-2.5">
              {profileSummary.visualization_stats.top_concepts.slice(0, 5).map((item) => (
                <div key={item.concept} className="flex items-center justify-between text-xs">
                  <span className="inline-flex items-center gap-1.5 font-medium text-neutral-800 capitalize">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> {item.concept.replace(/_/g, ' ')}
                  </span>
                  <span className="font-semibold text-orange-600">{item.count} runs</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Released Results */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold text-neutral-900 flex items-center gap-2">
          <Award className="w-5 h-5 text-orange-600" /> Previous Results
        </h2>
        {(data.results || []).length === 0 ? (
          <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-6 text-center text-sm text-neutral-500">
            Results will appear here once released by your instructor.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(data.results || []).map((r) => (
              <div key={r.report_id} className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm flex items-center justify-between gap-4">
                <div>
                  <h3 className="font-bold text-neutral-900">{r.exam_title}</h3>
                  <p className="text-sm font-semibold text-orange-600 mt-1">
                    {r.obtained_marks} / {r.total_marks} ({r.percentage}%)
                  </p>
                  <span className={`inline-block mt-1 px-2 py-0.5 rounded-full text-xs font-semibold ${r.passed ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'}`}>
                    {r.passed ? 'Passed' : 'Needs Improvement'}
                  </span>
                </div>
                <div className="flex flex-col gap-2">
                  <button
                    onClick={() => navigate(`/student/results/${r.attempt_id}`)}
                    className="rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-3 py-1.5 text-xs font-semibold"
                  >
                    View Report
                  </button>
                  <button
                    onClick={() => downloadPdfWithAuth(`/student/results/${r.attempt_id}/pdf`, `Result_${data.student.student_code}.pdf`)}
                    className="inline-flex items-center justify-center gap-1 rounded-xl border border-neutral-200 px-3 py-1.5 text-xs font-medium hover:bg-neutral-50"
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
          <h2 className="text-lg font-bold text-neutral-900">Completed Examinations</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(data.completed_exams || []).map((ex) => renderExamCard(ex, false))}
          </div>
        </section>
      )}
    </div>
  );
};
