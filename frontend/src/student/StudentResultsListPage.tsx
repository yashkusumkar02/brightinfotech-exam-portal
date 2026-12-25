import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Award, CheckCircle2, FileDown, TrendingUp, XCircle } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadPdfWithAuth } from '../services/api';

interface ReleasedResultItem {
  report_id: string;
  attempt_id: string;
  exam_id: string;
  exam_title: string;
  obtained_marks: number;
  total_marks: number;
  percentage: number;
  passed: boolean;
  generated_at: string;
}

interface DashboardResponse {
  student: {
    student_code: string;
    full_name: string;
  };
  results: ReleasedResultItem[];
}

export const StudentResultsListPage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest<DashboardResponse>('/student/dashboard')
      .then(setData)
      .catch((err) => showToast(err.message || 'Failed to load results', 'error'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingSpinner label="Loading results..." />;
  if (!data) return null;

  const results = data.results || [];
  const passedCount = results.filter((r) => r.passed).length;
  const avgPct =
    results.length > 0
      ? (results.reduce((acc, r) => acc + Number(r.percentage || 0), 0) / results.length).toFixed(1)
      : '0.0';

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-orange-600">
            <Award className="w-3.5 h-3.5" /> Performance Reports
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">My Results</h1>
          <p className="text-sm text-neutral-500 mt-0.5">
            Inspect detailed scorecards, topic breakdowns, weak-area guidance, and downloadable PDF reports.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-neutral-50 border border-neutral-200 px-4 py-2 text-center">
            <div className="text-xs text-neutral-500">Released</div>
            <div className="text-lg font-bold text-neutral-900">{results.length}</div>
          </div>
          <div className="rounded-xl bg-orange-50 border border-orange-200 px-4 py-2 text-center">
            <div className="text-xs text-orange-700">Avg Score</div>
            <div className="text-lg font-bold text-orange-700">{avgPct}%</div>
          </div>
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2 text-center">
            <div className="text-xs text-emerald-700">Passed</div>
            <div className="text-lg font-bold text-emerald-700">{passedCount}</div>
          </div>
        </div>
      </div>

      {results.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-12 text-center space-y-2">
          <TrendingUp className="w-8 h-8 text-orange-500 mx-auto" />
          <p className="text-sm font-semibold text-neutral-800">No released results yet</p>
          <p className="text-xs text-neutral-500">
            Completed exam scorecards appear here as soon as your instructor publishes results.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {results.map((r) => (
            <div
              key={r.report_id}
              className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm flex flex-col justify-between gap-4 hover:border-orange-300 transition"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-neutral-900">{r.exam_title}</h2>
                  <p className="text-xs text-neutral-500 mt-1">
                    Published {r.generated_at ? new Date(r.generated_at).toLocaleDateString() : 'Recently'}
                  </p>
                </div>
                <span
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold ${
                    r.passed ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'
                  }`}
                >
                  {r.passed ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
                  {r.passed ? 'Passed' : 'Needs Improvement'}
                </span>
              </div>

              <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3 flex items-center justify-between">
                <div>
                  <div className="text-xs text-neutral-500">Marks Obtained</div>
                  <div className="text-lg font-bold text-neutral-900">
                    {r.obtained_marks} / {r.total_marks}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-xs text-neutral-500">Percentage</div>
                  <div className="text-lg font-bold text-orange-600">{r.percentage}%</div>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={() => navigate(`/student/results/${r.attempt_id}`)}
                  className="flex-1 rounded-xl bg-orange-600 hover:bg-orange-700 text-white py-2 text-xs font-semibold transition"
                >
                  View Detailed Scorecard
                </button>
                <button
                  onClick={() => downloadPdfWithAuth(`/student/results/${r.attempt_id}/pdf`, `Result_${data.student.student_code}.pdf`)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-200 hover:bg-neutral-50 px-3.5 py-2 text-xs font-semibold text-neutral-700 transition"
                >
                  <FileDown className="w-3.5 h-3.5" /> PDF
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
