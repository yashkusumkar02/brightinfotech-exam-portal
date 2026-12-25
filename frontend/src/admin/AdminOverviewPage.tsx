import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertCircle,
  Award,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  ClipboardList,
  Layers,
  Mail,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  Users,
} from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface OverviewData {
  metrics: {
    total_students: number;
    active_students: number;
    logged_in_students_24h?: number;
    total_batches: number;
    total_exams: number;
    upcoming_exams: number;
    active_exams: number;
    completed_exams: number;
    total_attempts: number;
    active_attempts?: number;
    flagged_attempts?: number;
    failed_auth_24h?: number;
    pending_invitations: number;
    failed_invitations: number;
    average_score: number;
    pass_percentage: number;
  };
  ai_health?: {
    recent_runs: number;
    success_count: number;
    failure_count: number;
    total_tokens?: number;
    estimated_cost_usd?: number;
    active_generations?: number;
    queued_requests?: number;
    max_concurrency?: number;
  };
  email_health?: {
    queued: number;
    sending: number;
    sent: number;
    delivered: number;
    bounced: number;
    failed: number;
    skipped: number;
  };
  security_events?: {
    id: string;
    event_type: string;
    actor_role: string;
    actor_identifier?: string | null;
    ip_address?: string | null;
    created_at: string;
  }[];
  recent_activity: {
    id: string;
    title: string;
    course_name: string;
    exam_date: string;
    status: string;
    total_marks: number;
  }[];
  performance_chart: {
    exam_title: string;
    avg_percentage: number;
    submissions: number;
  }[];
}

export const AdminOverviewPage: React.FC = () => {
  const { showToast } = useToast();
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest<OverviewData>('/admin/overview')
      .then(setData)
      .catch((err) => showToast(err.message || 'Failed to load dashboard overview', 'error'))
      .finally(() => setLoading(false));
  }, [showToast]);

  if (loading) return <LoadingSpinner label="Loading DRISHTI overview..." />;
  if (!data) return null;

  const cards = [
    { label: 'Total Students', value: data.metrics.total_students, icon: Users, color: 'bg-indigo-50 text-indigo-600 dark:bg-indigo-950 dark:text-indigo-300' },
    { label: 'Total Batches', value: data.metrics.total_batches, icon: Layers, color: 'bg-blue-50 text-blue-600 dark:bg-blue-950 dark:text-blue-300' },
    { label: 'Total Exams', value: data.metrics.total_exams, icon: ClipboardList, color: 'bg-navy-50 text-navy-800 dark:bg-slate-800 dark:text-indigo-300' },
    { label: 'Upcoming Exams', value: data.metrics.upcoming_exams, icon: CalendarClock, color: 'bg-amber-50 text-amber-600 dark:bg-amber-950 dark:text-amber-300' },
    { label: 'Active Attempts', value: data.metrics.active_attempts ?? 0, icon: Activity, color: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-950 dark:text-emerald-300' },
    { label: 'Completed Exams', value: data.metrics.completed_exams, icon: BookOpen, color: 'bg-purple-50 text-purple-600 dark:bg-purple-950 dark:text-purple-300' },
    { label: 'Flagged Sessions', value: data.metrics.flagged_attempts ?? 0, icon: ShieldAlert, color: 'bg-rose-50 text-rose-600 dark:bg-rose-950 dark:text-rose-300' },
    { label: 'Failed Auth (24h)', value: data.metrics.failed_auth_24h ?? 0, icon: AlertCircle, color: 'bg-amber-50 text-amber-600 dark:bg-amber-950 dark:text-amber-300' },
    { label: 'Pending Invitations', value: data.metrics.pending_invitations, icon: Mail, color: 'bg-sky-50 text-sky-600 dark:bg-sky-950 dark:text-sky-300' },
    { label: 'Failed Emails', value: data.metrics.failed_invitations, icon: AlertCircle, color: 'bg-rose-50 text-rose-600 dark:bg-rose-950 dark:text-rose-300' },
    { label: 'Pass Rate', value: `${data.metrics.pass_percentage}%`, icon: Award, color: 'bg-teal-50 text-teal-600 dark:bg-teal-950 dark:text-teal-300' },
    { label: 'Average Score', value: `${data.metrics.average_score}%`, icon: TrendingUp, color: 'bg-indigo-50 text-indigo-600 dark:bg-indigo-950 dark:text-indigo-300' },
    {
      label: 'AI Concurrency & Tokens',
      value: data.ai_health
        ? `${data.ai_health.active_generations ?? 0}/${data.ai_health.max_concurrency ?? 4} • ${((data.ai_health.total_tokens ?? 0) / 1000).toFixed(1)}k tok`
        : '0/4',
      icon: Sparkles,
      color: 'bg-violet-50 text-violet-600 dark:bg-violet-950 dark:text-violet-300',
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Admin Overview</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Unified DRISHTI platform metrics across Code Visualizer, Practice Arena, batches, and scheduled examinations.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div
              key={c.label}
              className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 shadow-sm flex items-center justify-between"
            >
              <div>
                <p className="text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wide">{c.label}</p>
                <p className="mt-1.5 text-2xl font-bold text-slate-900 dark:text-white">{c.value}</p>
              </div>
              <div className={`w-11 h-11 rounded-xl flex items-center justify-center ${c.color}`}>
                <Icon className="w-5 h-5" />
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900 dark:text-white mb-4">
            Recent Exam Performance (%)
          </h2>
          {data.performance_chart.length === 0 ? (
            <div className="py-10 text-center text-sm text-slate-400">
              No examination submissions recorded yet.
            </div>
          ) : (
            <div className="space-y-4">
              {data.performance_chart.map((item, idx) => (
                <div key={idx}>
                  <div className="flex justify-between text-xs font-medium mb-1">
                    <span className="text-neutral-700 truncate pr-2">{item.exam_title}</span>
                    <span className="text-orange-600">
                      {item.avg_percentage}% ({item.submissions} submissions)
                    </span>
                  </div>
                  <div className="w-full h-3 rounded-full bg-neutral-100 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-orange-600 transition-all duration-500"
                      style={{ width: `${Math.min(100, Math.max(4, item.avg_percentage))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900 dark:text-white mb-4">
            Recent Examination Activity
          </h2>
          {data.recent_activity.length === 0 ? (
            <div className="py-10 text-center text-sm text-slate-400">
              No examinations created yet. Create your first exam in Examinations.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.recent_activity.map((exam) => (
                <div key={exam.id} className="py-3 flex items-center justify-between gap-4">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">{exam.title}</p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {exam.course_name} • {exam.exam_date} • {exam.total_marks} Marks
                    </p>
                  </div>
                  <span
                    className={`shrink-0 px-2.5 py-1 rounded-full text-xs font-semibold capitalize ${
                      exam.status === 'live'
                        ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
                        : exam.status === 'scheduled'
                        ? 'bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300'
                        : exam.status === 'completed'
                        ? 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
                        : 'bg-amber-100 text-amber-700'
                    }`}
                  >
                    {exam.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {(data.email_health || (data.security_events && data.security_events.length > 0)) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {data.email_health && (
            <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm space-y-3">
              <h2 className="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                <Mail className="w-4 h-4 text-sky-600" /> Email Outbox & Delivery Status
              </h2>
              <div className="grid grid-cols-3 sm:grid-cols-4 gap-3 text-xs">
                <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800"><div className="text-slate-500">Queued</div><div className="text-lg font-bold">{data.email_health.queued}</div></div>
                <div className="p-3 rounded-xl bg-sky-50 dark:bg-sky-950/40"><div className="text-sky-600">Sent</div><div className="text-lg font-bold">{data.email_health.sent}</div></div>
                <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40"><div className="text-emerald-600">Delivered</div><div className="text-lg font-bold">{data.email_health.delivered}</div></div>
                <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-950/40"><div className="text-rose-600">Failed/Bounced</div><div className="text-lg font-bold">{data.email_health.failed + data.email_health.bounced}</div></div>
              </div>
              <p className="text-xs text-slate-500">
                Active students logged in (24h): <strong>{data.metrics.logged_in_students_24h ?? 0}</strong> • AI Cost Est: <strong>${(data.ai_health?.estimated_cost_usd ?? 0).toFixed(4)}</strong>
              </p>
            </div>
          )}

          <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm space-y-3">
            <h2 className="text-base font-semibold text-slate-900 dark:text-white flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-rose-600" /> Recent Security & Audit Events
            </h2>
            {!data.security_events || data.security_events.length === 0 ? (
              <p className="text-xs text-slate-400 py-4">No security audit events logged yet.</p>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-56 overflow-y-auto text-xs">
                {data.security_events.map((ev) => (
                  <div key={ev.id} className="py-2 flex justify-between gap-2">
                    <div>
                      <span className="font-semibold text-slate-800 dark:text-slate-200">{ev.event_type}</span>
                      <span className="text-slate-500 ml-1.5">
                        ({ev.actor_role}{ev.actor_identifier ? `: ${ev.actor_identifier}` : ''})
                      </span>
                    </div>
                    <span className="text-slate-400 font-mono shrink-0">{new Date(ev.created_at).toLocaleTimeString()}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* DRISHTI Platform Learning Telemetry Summary */}
      <div className="rounded-2xl bg-white dark:bg-slate-900 border border-neutral-200 dark:border-slate-800 p-6 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-orange-600">DRISHTI • Interactive Coding &amp; Learning Platform</span>
          <h2 className="text-base font-bold text-neutral-900 dark:text-white mt-0.5">Code Visualizer, Practice Arena &amp; Examination Activity</h2>
          <p className="text-xs text-neutral-500 dark:text-neutral-400 mt-1">
            Total Visualization Sessions: <strong className="text-neutral-900 dark:text-white">{(data.metrics as any).total_visualization_sessions ?? 0}</strong> • Active Students Using Visualizer: <strong className="text-orange-600">{(data.metrics as any).active_visualizer_students ?? 0}</strong>
          </p>
        </div>
      </div>
    </div>
  );
};
