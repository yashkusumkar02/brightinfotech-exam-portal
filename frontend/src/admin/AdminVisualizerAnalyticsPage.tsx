import React, { useEffect, useState } from 'react';
import { Activity, AlertTriangle, BarChart3, Eye, Layers, Sparkles, Users } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface VisualizerAnalyticsData {
  summary?: {
    total_sessions?: number;
    active_students_using_visualizer?: number;
    total_steps_traced?: number;
    error_count?: number;
    error_rate_pct?: number;
  };
  top_concepts?: { concept: string; count: number }[];
  top_templates?: { template_id?: string; title: string; category?: string; runs?: number; count?: number }[];
  error_breakdown?: { error_type: string; count: number }[];
  batch_activity?: {
    batch_id: string;
    batch_name: string;
    total_students?: number;
    active_visualizer_students?: number;
    total_sessions?: number;
    session_count?: number;
  }[];
  student_activity?: {
    student_id: string;
    full_name: string;
    student_code: string;
    batches?: string[];
    batch_name?: string;
    total_sessions?: number;
    session_count?: number;
    total_steps_traced?: number;
    total_steps?: number;
    error_sessions?: number;
    error_count?: number;
    top_concepts?: string[];
    last_visualized_at?: string | null;
    last_active_at?: string | null;
  }[];
  daily_trend?: { date: string; sessions: number }[];
}

export const AdminVisualizerAnalyticsPage: React.FC = () => {
  const { showToast } = useToast();
  const [data, setData] = useState<VisualizerAnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  useEffect(() => {
    apiRequest<VisualizerAnalyticsData>('/admin/visualizer/analytics')
      .then((res) => {
        if (res && typeof res === 'object' && 'summary' in res) {
          setData(res);
        } else {
          setLoadError('Unexpected analytics response format from server.');
        }
      })
      .catch((err) => {
        const msg = err.message || 'Failed to load visualizer analytics';
        setLoadError(msg);
        showToast(msg, 'error');
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingSpinner label="Loading DRISHTI Code Visualizer Analytics..." />;
  if (loadError) {
    return (
      <div className="rounded-2xl bg-white border border-rose-200 p-6 shadow-sm text-center space-y-2">
        <AlertTriangle className="w-7 h-7 text-rose-600 mx-auto" />
        <h2 className="text-base font-bold text-neutral-900">Unable to load Code Visualization Analytics</h2>
        <p className="text-xs text-neutral-600">{loadError}</p>
      </div>
    );
  }
  if (!data) return null;

  const summary = {
    total_sessions: data.summary?.total_sessions ?? 0,
    active_students_using_visualizer: data.summary?.active_students_using_visualizer ?? 0,
    total_steps_traced: data.summary?.total_steps_traced ?? 0,
    error_count: data.summary?.error_count ?? 0,
    error_rate_pct: data.summary?.error_rate_pct ?? 0,
  };
  const top_concepts = Array.isArray(data.top_concepts) ? data.top_concepts : [];
  const top_templates = Array.isArray(data.top_templates) ? data.top_templates : [];
  const error_breakdown = Array.isArray(data.error_breakdown) ? data.error_breakdown : [];
  const batch_activity = Array.isArray(data.batch_activity) ? data.batch_activity : [];
  const student_activity = Array.isArray(data.student_activity) ? data.student_activity : [];
  const daily_trend = Array.isArray(data.daily_trend) ? data.daily_trend : [];
  const maxTrend = Math.max(...daily_trend.map((d) => Number(d?.sessions || 0)), 1);
  const maxConcept = Math.max(...top_concepts.map((c) => Number(c?.count || 0)), 1);

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-orange-600">
            <Eye className="w-3.5 h-3.5" /> Interactive Learning Telemetry
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">Code Visualization Analytics</h1>
          <p className="text-sm text-neutral-500 mt-0.5">
            Track real student engagement, practiced Python concepts, common execution errors, and batch-level visualizer adoption.
          </p>
        </div>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-neutral-500">Total Visualizations</span>
            <Eye className="w-4 h-4 text-orange-600" />
          </div>
          <div className="text-2xl font-bold text-neutral-900 mt-2">{summary.total_sessions}</div>
          <p className="text-xs text-neutral-500 mt-1">Executed trace sessions</p>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-neutral-500">Active Visualizer Students</span>
            <Users className="w-4 h-4 text-neutral-700" />
          </div>
          <div className="text-2xl font-bold text-neutral-900 mt-2">{summary.active_students_using_visualizer}</div>
          <p className="text-xs text-neutral-500 mt-1">Unique students tracing code</p>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-neutral-500">Total Steps Traced</span>
            <Layers className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="text-2xl font-bold text-neutral-900 mt-2">{summary.total_steps_traced}</div>
          <p className="text-xs text-neutral-500 mt-1">Cumulative execution frames</p>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-neutral-500">Error Rate</span>
            <AlertTriangle className="w-4 h-4 text-rose-600" />
          </div>
          <div className="text-2xl font-bold text-neutral-900 mt-2">{summary.error_rate_pct}%</div>
          <p className="text-xs text-neutral-500 mt-1">{summary.error_count} sessions with errors</p>
        </div>
      </div>

      {/* 14-day trend & Concept distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
            <BarChart3 className="w-4 h-4 text-orange-600" /> 14-Day Visualization Activity
          </h2>
          {daily_trend.length === 0 ? (
            <p className="text-xs text-neutral-500 py-8 text-center">No daily sessions recorded yet.</p>
          ) : (
            <div className="flex items-end gap-2 h-40 pt-4">
              {daily_trend.map((d) => {
                const heightPct = Math.round((d.sessions / maxTrend) * 100);
                return (
                  <div key={d.date} className="flex-1 flex flex-col items-center gap-1.5 min-w-0">
                    <span className="text-[10px] font-semibold text-neutral-600">{d.sessions}</span>
                    <div className="w-full flex items-end justify-center h-24 bg-neutral-100 rounded-lg overflow-hidden">
                      <div
                        className="w-full bg-orange-600 rounded-t-md transition-all"
                        style={{ height: `${d.sessions === 0 ? 4 : Math.max(12, heightPct)}%` }}
                        title={`${d.date}: ${d.sessions} sessions`}
                      />
                    </div>
                    <span className="text-[10px] text-neutral-400 truncate w-full text-center">
                      {d.date.slice(5)}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-orange-600" /> Top Visualized Python Concepts
          </h2>
          {top_concepts.length === 0 ? (
            <p className="text-xs text-neutral-500 py-8 text-center">No concept telemetry recorded yet.</p>
          ) : (
            <div className="space-y-3">
              {top_concepts.map((item) => {
                const widthPct = Math.round((item.count / maxConcept) * 100);
                return (
                  <div key={item.concept} className="space-y-1">
                    <div className="flex justify-between text-xs font-semibold">
                      <span className="capitalize text-neutral-800">{item.concept.replace(/_/g, ' ')}</span>
                      <span className="text-orange-600">{item.count} runs</span>
                    </div>
                    <div className="h-2.5 rounded-full bg-neutral-100 overflow-hidden">
                      <div className="h-full rounded-full bg-orange-600" style={{ width: `${Math.max(8, widthPct)}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Templates & Errors */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm space-y-3">
          <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
            <Activity className="w-4 h-4 text-orange-600" /> Most Visualized Templates
          </h2>
          {top_templates.length === 0 ? (
            <p className="text-xs text-neutral-500 py-4">Students have not launched seeded templates yet.</p>
          ) : (
            <div className="divide-y divide-neutral-100">
              {top_templates.map((t, idx) => (
                <div key={t.template_id || `${t.title}-${idx}`} className="py-2.5 flex items-center justify-between text-sm">
                  <div>
                    <div className="font-semibold text-neutral-900">{t.title}</div>
                    <div className="text-xs text-neutral-500">{t.category || 'Python Program'}</div>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 text-xs font-semibold">
                    {t.runs ?? t.count ?? 0} runs
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm space-y-3">
          <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-600" /> Common Execution Errors
          </h2>
          {error_breakdown.length === 0 ? (
            <p className="text-xs text-neutral-500 py-4">No syntax or runtime errors recorded in visualization runs.</p>
          ) : (
            <div className="divide-y divide-neutral-100">
              {error_breakdown.map((e) => (
                <div key={e.error_type} className="py-2.5 flex items-center justify-between text-sm">
                  <span className="font-mono text-xs font-semibold text-neutral-800">{e.error_type}</span>
                  <span className="px-2.5 py-0.5 rounded-full bg-rose-50 text-rose-700 text-xs font-semibold">
                    {e.count} occurrences
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Batch-wise Activity */}
      <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-neutral-900">Batch-Wise Visualizer Engagement</h2>
        {batch_activity.length === 0 ? (
          <p className="text-xs text-neutral-500">No batches available yet.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {batch_activity.map((b) => (
              <div key={b.batch_id} className="rounded-xl border border-neutral-200 bg-neutral-50 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="font-bold text-neutral-900 text-sm">{b.batch_name}</h3>
                  <span className="px-2 py-0.5 rounded-full bg-orange-100 text-orange-700 text-[11px] font-semibold">
                    {b.total_sessions ?? b.session_count ?? 0} runs
                  </span>
                </div>
                <div className="text-xs text-neutral-600 flex justify-between">
                  <span>Enrolled: {b.total_students}</span>
                  <span>Active in Visualizer: {b.active_visualizer_students}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Student-wise Table */}
      <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-neutral-900">Student-Wise Visualization Activity</h2>
        {student_activity.length === 0 ? (
          <p className="text-xs text-neutral-500 py-4">No student visualization sessions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-neutral-50 text-xs uppercase text-neutral-500">
                <tr>
                  <th className="px-4 py-2.5">Student</th>
                  <th className="px-4 py-2.5">Batch</th>
                  <th className="px-4 py-2.5">Sessions</th>
                  <th className="px-4 py-2.5">Steps Traced</th>
                  <th className="px-4 py-2.5">Errors</th>
                  <th className="px-4 py-2.5">Top Concepts</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100">
                {student_activity.map((s) => (
                  <tr key={s.student_id} className="hover:bg-neutral-50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-neutral-900">{s.full_name}</div>
                      <div className="text-xs font-mono text-orange-600">{s.student_code}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-neutral-600">
                      {Array.isArray(s.batches) && s.batches.length > 0
                        ? s.batches.join(', ')
                        : s.batch_name || 'Unassigned'}
                    </td>
                    <td className="px-4 py-3 font-semibold text-neutral-900">
                      {s.total_sessions ?? s.session_count ?? 0}
                    </td>
                    <td className="px-4 py-3 text-neutral-700">
                      {s.total_steps_traced ?? s.total_steps ?? 0}
                    </td>
                    <td className="px-4 py-3 text-rose-600 font-medium">
                      {s.error_sessions ?? s.error_count ?? 0}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {(Array.isArray(s.top_concepts) ? s.top_concepts : []).map((c) => (
                          <span key={c} className="px-2 py-0.5 rounded-md bg-orange-50 text-orange-700 text-[11px] font-medium">
                            {c}
                          </span>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
