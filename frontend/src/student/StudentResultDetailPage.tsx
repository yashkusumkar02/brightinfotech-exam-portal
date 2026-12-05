import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, FileDown } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ResultScorecard } from '../components/ResultScorecard';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadFileWithAuth } from '../services/api';
import { ResultSummary } from '../types';

export const StudentResultDetailPage: React.FC = () => {
  const { attemptId } = useParams<{ attemptId: string }>();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const [report, setReport] = useState<ResultSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest<ResultSummary>(`/student/results/${attemptId}`)
      .then(setReport)
      .catch((err) => showToast(err.message || 'Results not available yet', 'error'))
      .finally(() => setLoading(false));
  }, [attemptId, showToast]);

  if (loading) return <LoadingSpinner label="Loading result report..." />;
  if (!report) {
    return (
      <div className="max-w-xl mx-auto rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-8 text-center space-y-4">
        <p className="text-sm text-slate-500">Results are not released yet or unavailable.</p>
        <button onClick={() => navigate('/student/dashboard')} className="rounded-xl bg-indigo-600 text-white px-4 py-2 text-sm font-semibold">
          Back to Dashboard
        </button>
      </div>
    );
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button onClick={() => navigate('/student/dashboard')} className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:underline">
          <ArrowLeft className="w-4 h-4" /> Back to Dashboard
        </button>
        <button
          onClick={() => downloadFileWithAuth(`/student/results/${attemptId}/pdf`, `BrightInfoTech_Result_${attemptId?.slice(0, 8)}.pdf`)}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 text-sm font-semibold transition"
        >
          <FileDown className="w-4 h-4" /> Download Official Scorecard PDF
        </button>
      </div>

      <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
        <ResultScorecard report={report} showHeaderMeta />
      </div>
    </div>
  );
};
