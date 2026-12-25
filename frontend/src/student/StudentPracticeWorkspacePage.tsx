import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { MessageSquareWarning, X } from 'lucide-react';
import { CodingWorkspace } from '../components/CodingWorkspace';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface WorkspaceQuestion {
  id: string;
  title: string;
  language: string;
  topic: string;
  difficulty: string;
  description: string;
  input_format: string;
  output_format: string;
  constraints: string;
  example_input: string;
  example_output: string;
  explanation: string;
  starter_code: string;
  curriculum_topics?: string[];
  public_test_cases: { case_number: number; input_data: string; expected_output: string }[];
  total_test_cases: number;
  hidden_test_cases_count: number;
  total_hints: number;
  revealed_hints: { hint_order: number; hint_text: string }[];
}

const FEEDBACK_CATEGORIES = [
  { value: 'too_difficult', label: 'Question is too difficult' },
  { value: 'unfamiliar_concept', label: 'Uses a concept not taught yet' },
  { value: 'unclear_statement', label: 'Unclear problem statement' },
  { value: 'incorrect_example', label: 'Incorrect sample example / output' },
  { value: 'test_case_issue', label: 'Test case issue' },
  { value: 'editor_issue', label: 'Editor or runner issue' },
  { value: 'other', label: 'Other feedback' },
];

export const StudentPracticeWorkspacePage: React.FC = () => {
  const { questionId } = useParams<{ questionId: string }>();
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [loading, setLoading] = useState(true);
  const [question, setQuestion] = useState<WorkspaceQuestion | null>(null);
  const [code, setCode] = useState('');
  const [completionStatus, setCompletionStatus] = useState<string>('not_started');
  const [attemptsCount, setAttemptsCount] = useState<number>(0);

  const [bottomCollapsed, setBottomCollapsed] = useState(false);
  const [bottomTab, setBottomTab] = useState<'stdin' | 'output' | 'tests' | 'submission'>('stdin');

  const [stdinInput, setStdinInput] = useState('');
  const [running, setRunning] = useState(false);
  const [testing, setTesting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [revealingHint, setRevealingHint] = useState(false);

  const [runOutput, setRunOutput] = useState<{
    status: string;
    stdout: string;
    stderr: string;
    execution_time_ms: number;
  } | null>(null);
  const [testResults, setTestResults] = useState<any | null>(null);
  const [submitResult, setSubmitResult] = useState<any | null>(null);

  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [feedbackCategory, setFeedbackCategory] = useState('too_difficult');
  const [feedbackComment, setFeedbackComment] = useState('');
  const [sendingFeedback, setSendingFeedback] = useState(false);

  useEffect(() => {
    if (!questionId) return;
    setLoading(true);
    apiRequest<any>(`/student/practice/questions/${questionId}`)
      .then((res) => {
        setQuestion(res.question);
        setCode(res.attempt?.saved_code ?? res.question.starter_code ?? '# Write your code here\n');
        setCompletionStatus(res.attempt?.status || 'not_started');
        setAttemptsCount(res.attempt?.attempts_count || 0);
        setStdinInput(res.question.example_input || '');
      })
      .catch((err) => {
        showToast(err.message || 'Unable to open practice question', 'error');
        navigate('/student/practice');
      })
      .finally(() => setLoading(false));
  }, [questionId]);

  const handleRevealHint = async () => {
    if (!question) return;
    setRevealingHint(true);
    try {
      const res = await apiRequest<any>(`/student/practice/questions/${question.id}/hints/reveal`, {
        method: 'POST',
      });
      setQuestion((prev) => (prev ? { ...prev, revealed_hints: res.revealed_hints || [] } : prev));
    } catch (err: any) {
      showToast(err.message || 'Failed to reveal hint', 'error');
    } finally {
      setRevealingHint(false);
    }
  };

  const handleRunCode = async () => {
    if (!question || !code.trim()) {
      showToast('Write your code before running.', 'error');
      return;
    }
    setRunning(true);
    setBottomCollapsed(false);
    setBottomTab('output');
    try {
      const res = await apiRequest<any>(`/student/practice/questions/${question.id}/run`, {
        method: 'POST',
        body: JSON.stringify({ code, stdin_input: stdinInput }),
      });
      setRunOutput(res);
      setCompletionStatus(res.completion_status || completionStatus);
    } catch (err: any) {
      showToast(err.message || 'Execution failed', 'error');
    } finally {
      setRunning(false);
    }
  };

  const handleRunTests = async () => {
    if (!question || !code.trim()) {
      showToast('Write your code before testing.', 'error');
      return;
    }
    setTesting(true);
    setBottomCollapsed(false);
    setBottomTab('tests');
    try {
      const res = await apiRequest<any>(`/student/practice/questions/${question.id}/test`, {
        method: 'POST',
        body: JSON.stringify({ code, language: question.language || 'python' }),
      });
      setTestResults(res);
      setCompletionStatus(res.completion_status || completionStatus);
    } catch (err: any) {
      showToast(err.message || 'Test run failed', 'error');
    } finally {
      setTesting(false);
    }
  };

  const handleSubmit = async () => {
    if (!question || !code.trim()) {
      showToast('Write your code before submitting.', 'error');
      return;
    }
    setSubmitting(true);
    setBottomCollapsed(false);
    setBottomTab('submission');
    try {
      const res = await apiRequest<any>(`/student/practice/questions/${question.id}/submit`, {
        method: 'POST',
        body: JSON.stringify({ code, language: question.language || 'python' }),
      });
      setSubmitResult(res);
      setCompletionStatus(res.completion_status || completionStatus);
      setAttemptsCount(res.attempts_count ?? attemptsCount + 1);
      showToast(
        res.submission_status === 'Accepted'
          ? 'Solution Accepted! Practice problem completed.'
          : `Submission evaluated: ${res.submission_status}`,
        res.submission_status === 'Accepted' ? 'success' : 'error',
      );
    } catch (err: any) {
      showToast(err.message || 'Submission failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSendFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question) return;
    setSendingFeedback(true);
    try {
      await apiRequest(`/student/practice/questions/${question.id}/feedback`, {
        method: 'POST',
        body: JSON.stringify({
          category: feedbackCategory,
          comment: feedbackComment.trim(),
        }),
      });
      showToast('Thank you! Your feedback has been sent to the instructor.', 'success');
      setFeedbackOpen(false);
      setFeedbackComment('');
    } catch (err: any) {
      showToast(err.message || 'Failed to submit feedback', 'error');
    } finally {
      setSendingFeedback(false);
    }
  };

  if (loading) return <LoadingSpinner label="Loading Practice Workspace..." />;
  if (!question) return null;

  const statusTone =
    completionStatus === 'completed'
      ? { label: 'Completed', tone: 'emerald' as const }
      : completionStatus === 'in_progress'
      ? { label: 'In Progress', tone: 'amber' as const }
      : { label: 'Not Started', tone: 'neutral' as const };

  return (
    <div className="space-y-3">
      <CodingWorkspace
        mode="practice"
        title={question.title}
        questionLabel="Practice Arena"
        language={question.language || 'python'}
        topic={question.topic}
        difficulty={question.difficulty}
        statusBadge={statusTone}
        description={question.description}
        inputFormat={question.input_format}
        outputFormat={question.output_format}
        constraints={question.constraints}
        exampleInput={question.example_input}
        exampleOutput={question.example_output}
        explanation={question.explanation}
        allowedConcepts={question.curriculum_topics || []}
        publicTestCases={question.public_test_cases || []}
        hiddenTestCasesCount={question.hidden_test_cases_count || 0}
        totalHints={question.total_hints || 0}
        revealedHints={question.revealed_hints || []}
        onRevealHint={handleRevealHint}
        revealingHint={revealingHint}
        code={code}
        starterCode={question.starter_code}
        onChangeCode={setCode}
        stdinInput={stdinInput}
        onChangeStdin={setStdinInput}
        onRunCode={handleRunCode}
        onRunTests={handleRunTests}
        onSubmitCode={handleSubmit}
        running={running}
        testing={testing}
        submitting={submitting}
        submitLabel="Submit Solution"
        runOutput={runOutput}
        testResults={testResults}
        submitResult={submitResult}
        bottomTab={bottomTab}
        onChangeBottomTab={setBottomTab}
        bottomCollapsed={bottomCollapsed}
        onToggleBottomCollapsed={() => setBottomCollapsed((c) => !c)}
        onFormatToast={(msg) => showToast(msg, 'success')}
        onOpenFeedback={() => setFeedbackOpen(true)}
        onBack={() => navigate('/student/practice')}
      />

      {feedbackOpen && (
        <div className="fixed inset-0 z-[80] bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-white border border-neutral-200 shadow-2xl overflow-hidden flex flex-col max-h-[calc(100dvh-40px)]">
            <div className="px-5 py-4 border-b border-neutral-100 flex items-center justify-between flex-shrink-0">
              <div className="flex items-center gap-2">
                <MessageSquareWarning className="w-4 h-4 text-orange-600" />
                <h3 className="text-sm font-bold text-neutral-900">Report Question Issue / Feedback</h3>
              </div>
              <button
                type="button"
                onClick={() => setFeedbackOpen(false)}
                className="p-1 rounded-lg hover:bg-neutral-100 text-neutral-500"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleSendFeedback} className="p-5 space-y-4 overflow-y-auto flex-1 min-h-0">
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">What issue did you notice?</label>
                <select
                  value={feedbackCategory}
                  onChange={(e) => setFeedbackCategory(e.target.value)}
                  className="w-full rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 text-sm text-neutral-900 focus:outline-none focus:border-orange-500"
                >
                  {FEEDBACK_CATEGORIES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Details (optional)
                </label>
                <textarea
                  rows={4}
                  value={feedbackComment}
                  onChange={(e) => setFeedbackComment(e.target.value)}
                  placeholder="Share which concept seemed unfamiliar or what was confusing..."
                  className="w-full rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 text-sm text-neutral-900 focus:outline-none focus:border-orange-500"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setFeedbackOpen(false)}
                  className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={sendingFeedback}
                  className="rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2 text-xs font-semibold disabled:opacity-50"
                >
                  {sendingFeedback ? 'Sending...' : 'Submit Feedback'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
