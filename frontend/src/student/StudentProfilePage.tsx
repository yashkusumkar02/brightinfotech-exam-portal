import React, { useEffect, useState } from 'react';
import { Award, CheckCircle2, Eye, Layers, Mail, Phone, Shield, User } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface StudentProfileResponse {
  student: {
    id: string;
    student_code: string;
    username: string;
    email: string;
    full_name: string;
    phone?: string | null;
    is_active: boolean;
    created_at?: string | null;
    batches: { id: string; name: string; course_name?: string }[];
  };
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

export const StudentProfilePage: React.FC = () => {
  const { showToast } = useToast();
  const [profile, setProfile] = useState<StudentProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest<StudentProfileResponse>('/student/profile')
      .then(setProfile)
      .catch((err) => showToast(err.message || 'Failed to load profile', 'error'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingSpinner label="Loading your profile..." />;
  if (!profile) return null;

  const { student, exam_stats, visualization_stats } = profile;
  const initials = (student.full_name || 'S')
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="space-y-6">
      {/* Header Card */}
      <div className="rounded-2xl bg-neutral-900 text-white p-6 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-2xl bg-orange-600 text-white font-bold text-xl flex items-center justify-center shadow-sm">
            {initials}
          </div>
          <div>
            <h1 className="text-2xl font-bold">{student.full_name}</h1>
            <p className="text-sm text-neutral-300 mt-0.5">
              Student ID: <span className="font-mono text-orange-400 font-semibold">{student.student_code}</span> • @{student.username}
            </p>
          </div>
        </div>
        <span
          className={`self-start sm:self-center inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold ${
            student.is_active ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'
          }`}
        >
          <CheckCircle2 className="w-3.5 h-3.5" />
          {student.is_active ? 'Active Student Account' : 'Inactive Account'}
        </span>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-neutral-500">Completed Exams</span>
            <Award className="w-4 h-4 text-orange-600" />
          </div>
          <div className="text-2xl font-bold text-neutral-900 mt-2">{exam_stats.completed_exams}</div>
          <p className="text-xs text-neutral-500 mt-1">{exam_stats.total_attempts} total attempts</p>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-neutral-500">Average Exam Score</span>
            <Award className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="text-2xl font-bold text-neutral-900 mt-2">{exam_stats.average_score}%</div>
          <p className="text-xs text-neutral-500 mt-1">Evaluated exam reports</p>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-neutral-500">Code Visualizations</span>
            <Eye className="w-4 h-4 text-orange-600" />
          </div>
          <div className="text-2xl font-bold text-neutral-900 mt-2">{visualization_stats.total_sessions}</div>
          <p className="text-xs text-neutral-500 mt-1">Saved trace sessions</p>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-neutral-500">Steps Traced</span>
            <Layers className="w-4 h-4 text-neutral-700" />
          </div>
          <div className="text-2xl font-bold text-neutral-900 mt-2">{visualization_stats.total_steps_traced}</div>
          <p className="text-xs text-neutral-500 mt-1">Line-by-line inspection steps</p>
        </div>
      </div>

      {/* Details + Practiced Concepts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
            <User className="w-4 h-4 text-orange-600" /> Account &amp; Batch Information
          </h2>
          <div className="space-y-3 text-sm">
            <div className="flex items-center justify-between py-2 border-b border-neutral-100">
              <span className="text-neutral-500 flex items-center gap-2"><Mail className="w-4 h-4" /> Email</span>
              <span className="font-medium text-neutral-900">{student.email}</span>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-neutral-100">
              <span className="text-neutral-500 flex items-center gap-2"><Phone className="w-4 h-4" /> Phone</span>
              <span className="font-medium text-neutral-900">{student.phone || 'Not provided'}</span>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-neutral-100">
              <span className="text-neutral-500 flex items-center gap-2"><Shield className="w-4 h-4" /> Username</span>
              <span className="font-mono text-neutral-900">{student.username}</span>
            </div>
            <div className="pt-2">
              <div className="text-xs font-semibold text-neutral-500 uppercase tracking-wider mb-2">Assigned Batches</div>
              <div className="flex flex-wrap gap-2">
                {student.batches.length === 0 ? (
                  <span className="text-xs text-neutral-400">No batches assigned yet.</span>
                ) : (
                  student.batches.map((b) => (
                    <span key={b.id} className="px-3 py-1 rounded-xl bg-orange-50 border border-orange-200 text-xs font-semibold text-orange-800">
                      {b.name} {b.course_name ? `(${b.course_name})` : ''}
                    </span>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
            <Eye className="w-4 h-4 text-orange-600" /> Python Concepts Practiced
          </h2>
          {visualization_stats.top_concepts.length === 0 ? (
            <div className="rounded-xl border border-dashed border-neutral-200 p-8 text-center text-sm text-neutral-500">
              Run programs in the Code Visualizer to track your practiced Python concepts.
            </div>
          ) : (
            <div className="space-y-3">
              {visualization_stats.top_concepts.map((c) => {
                const maxCount = Math.max(...visualization_stats.top_concepts.map((x) => x.count), 1);
                const pct = Math.round((c.count / maxCount) * 100);
                return (
                  <div key={c.concept} className="space-y-1">
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span className="text-neutral-800 capitalize">{c.concept.replace(/_/g, ' ')}</span>
                      <span className="text-orange-600">{c.count} sessions</span>
                    </div>
                    <div className="h-2.5 rounded-full bg-neutral-100 overflow-hidden">
                      <div className="h-full rounded-full bg-orange-600" style={{ width: `${Math.max(10, pct)}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
