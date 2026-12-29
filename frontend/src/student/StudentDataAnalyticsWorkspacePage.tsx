import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import Editor from '@monaco-editor/react';
import {
  ArrowLeft,
  Bot,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FlaskConical,
  Lightbulb,
  Maximize2,
  MessageSquareWarning,
  Minimize2,
  Play,
  RotateCcw,
  Send,
  Terminal,
  X,
  XCircle,
} from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadFileWithAuth } from '../services/api';

const FEEDBACK_CATEGORIES = [
  { value: 'question_easy', label: 'The question was easy' },
  { value: 'question_difficult', label: 'The question was difficult' },
  { value: 'unclear_instructions', label: 'I did not understand the instructions' },
  { value: 'need_more_examples', label: 'I need another example' },
  { value: 'error_in_question', label: 'I found an error in the question' },
  { value: 'other', label: 'Other feedback' },
];

export const StudentDataAnalyticsWorkspacePage: React.FC = () => {
  const { questionId } = useParams<{ questionId: string }>();
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [loading, setLoading] = useState(true);
  const [question, setQuestion] = useState<any | null>(null);
  const [code, setCode] = useState('');
  const [selectedAnswer, setSelectedAnswer] = useState('');
  const [stdinInput, setStdinInput] = useState('');
  const [completionStatus, setCompletionStatus] = useState('not_started');

  const [bottomTab, setBottomTab] = useState<'output' | 'tests' | 'stdin' | 'submission'>('output');
  const [fullscreen, setFullscreen] = useState(false);

  const [running, setRunning] = useState(false);
  const [testing, setTesting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [revealingHint, setRevealingHint] = useState(false);

  const [runResult, setRunResult] = useState<any | null>(null);
  const [testResult, setTestResult] = useState<any | null>(null);
  const [submitResult, setSubmitResult] = useState<any | null>(null);

  // Curriculum-Safe AI Tutor
  const [tutorOpen, setTutorOpen] = useState(false);
  const [tutorPrompt, setTutorPrompt] = useState('');
  const [tutorReply, setTutorReply] = useState<string | null>(null);
  const [askingTutor, setAskingTutor] = useState(false);

  // Student Feedback
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [feedbackCategory, setFeedbackCategory] = useState('question_difficult');
  const [feedbackComment, setFeedbackComment] = useState('');

  useEffect(() => {
    if (!questionId) return;
    setLoading(true);
    apiRequest<any>(`/student/analytics/questions/${questionId}`)
      .then((res) => {
        setQuestion(res.question);
        setCode(res.attempt?.saved_code ?? res.question.starter_code ?? '');
        setSelectedAnswer(res.attempt?.selected_answer || '');
        setCompletionStatus(res.attempt?.status || 'not_started');
        setStdinInput(res.question.example_input || '');
      })
      .catch((err) => {
        const msg = err?.message || 'Unable to open Data Analytics exercise';
        showToast(msg, 'error');
        navigate(msg.toLowerCase().includes('batch') || msg.toLowerCase().includes('not enabled') ? '/student/dashboard' : '/student/data-analytics');
      })
      .finally(() => setLoading(false));
  }, [questionId]);

  const handleRevealHint = async () => {
    if (!question) return;
    setRevealingHint(true);
    try {
      const res = await apiRequest<any>(`/student/analytics/questions/${question.id}/hint`, { method: 'POST' });
      setQuestion((q: any) => (q ? { ...q, revealed_hints: res.revealed_hints || [] } : q));
    } catch (err: any) {
      showToast(err.message || 'Failed to reveal hint', 'error');
    } finally {
      setRevealingHint(false);
    }
  };

  const handleRunCode = async () => {
    if (!question || !code.trim()) return;
    setRunning(true);
    setBottomTab('output');
    try {
      const res = await apiRequest<any>(`/student/analytics/questions/${question.id}/run`, {
        method: 'POST',
        body: JSON.stringify({ code, stdin_input: stdinInput }),
      });
      setRunResult(res);
      setCompletionStatus(res.completion_status || completionStatus);
    } catch (err: any) {
      showToast(err.message || 'Execution failed', 'error');
    } finally {
      setRunning(false);
    }
  };

  const handleRunTests = async () => {
    if (!question || !code.trim()) return;
    setTesting(true);
    setBottomTab('tests');
    try {
      const res = await apiRequest<any>(`/student/analytics/questions/${question.id}/test`, {
        method: 'POST',
        body: JSON.stringify({ code, stdin_input: stdinInput }),
      });
      setTestResult(res);
    } catch (err: any) {
      showToast(err.message || 'Test run failed', 'error');
    } finally {
      setTesting(false);
    }
  };

  const handleSubmit = async () => {
    if (!question) return;
    setSubmitting(true);
    setBottomTab('submission');
    try {
      const isObj = ['mcq', 'output_prediction', 'identify_code'].includes(question.question_type);
      const res = await apiRequest<any>(`/student/analytics/questions/${question.id}/submit`, {
        method: 'POST',
        body: JSON.stringify(isObj ? { selected_answer: selectedAnswer } : { code }),
      });
      setSubmitResult(res);
      setCompletionStatus(res.completion_status || completionStatus);
      showToast(res.is_correct ? 'Great job! Solution accepted.' : 'Submitted. Check feedback & test details.', res.is_correct ? 'success' : 'info');
    } catch (err: any) {
      showToast(err.message || 'Submission failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleAskTutor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question || !tutorPrompt.trim()) return;
    setAskingTutor(true);
    try {
      const res = await apiRequest<any>(`/student/analytics/questions/${question.id}/tutor`, {
        method: 'POST',
        body: JSON.stringify({
          message: tutorPrompt,
          code,
          last_stdout: runResult?.stdout || '',
          last_stderr: runResult?.stderr || '',
        }),
      });
      setTutorReply(res.reply);
    } catch (err: any) {
      showToast(err.message || 'Tutor unavailable', 'error');
    } finally {
      setAskingTutor(false);
    }
  };

  const handleSubmitFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question) return;
    try {
      await apiRequest('/student/analytics/feedback', {
        method: 'POST',
        body: JSON.stringify({
          question_id: question.id,
          practice_set_id: question.practice_set_id,
          category: feedbackCategory,
          comment: feedbackComment,
        }),
      });
      showToast('Feedback submitted to your instructor.', 'success');
      setFeedbackOpen(false);
      setFeedbackComment('');
    } catch (err: any) {
      showToast(err.message || 'Failed to send feedback', 'error');
    }
  };

  if (loading) return <LoadingSpinner label="Opening Data Analytics Workspace..." />;
  if (!question) return null;

  const isObjective = ['mcq', 'output_prediction', 'identify_code'].includes(question.question_type);

  return (
    <div className={fullscreen ? 'fixed inset-0 z-50 bg-[#F6F7F9] p-4 flex flex-col gap-3 overflow-y-auto' : 'space-y-4'}>
      {/* Top Toolbar */}
      <div className="rounded-2xl border border-neutral-200 bg-white px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-sm">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => navigate('/student/data-analytics')}
            className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 hover:bg-neutral-50 px-3 py-1.5 text-xs font-semibold text-neutral-700"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back
          </button>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <span className="px-2 py-0.5 rounded-full bg-orange-100 text-orange-800 font-bold uppercase">{question.library}</span>
              <span className="px-2 py-0.5 rounded-full bg-neutral-100 text-neutral-700 font-semibold">{question.topic_name}</span>
              <span className="px-2 py-0.5 rounded-full bg-neutral-100 text-neutral-700 capitalize">{question.difficulty}</span>
              <span className={`px-2 py-0.5 rounded-full font-bold capitalize ${completionStatus === 'completed' ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-800'}`}>
                {completionStatus.replace(/_/g, ' ')}
              </span>
            </div>
            <h1 className="text-base font-bold text-neutral-900 truncate mt-0.5">{question.title}</h1>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {question.ai_assistant_enabled && (
            <button
              type="button"
              onClick={() => setTutorOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-orange-200 bg-orange-50 hover:bg-orange-100 text-orange-800 px-3 py-1.5 text-xs font-semibold"
            >
              <Bot className="w-3.5 h-3.5" /> Ask AI Tutor
            </button>
          )}
          <button
            type="button"
            onClick={() => setFeedbackOpen(true)}
            className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 hover:bg-neutral-50 px-3 py-1.5 text-xs font-semibold text-neutral-700"
          >
            <MessageSquareWarning className="w-3.5 h-3.5" /> Feedback
          </button>
          {!isObjective && (
            <button
              type="button"
              onClick={() => setFullscreen((f) => !f)}
              className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 hover:bg-neutral-50 px-2.5 py-1.5 text-xs font-semibold text-neutral-700"
            >
              {fullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
            </button>
          )}
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className={`grid grid-cols-1 ${isObjective ? 'lg:grid-cols-1' : 'lg:grid-cols-12'} gap-4 flex-1`}>
        {/* Left Panel: Problem Statement, Dataset Preview & Hints */}
        <div className={`${isObjective ? 'max-w-3xl mx-auto w-full' : 'lg:col-span-5'} rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm space-y-4 overflow-y-auto max-h-[78vh]`}>
          <div className="space-y-2">
            <h2 className="text-sm font-bold uppercase tracking-wider text-orange-600">Problem Statement</h2>
            <p className="text-sm text-neutral-800 whitespace-pre-wrap leading-relaxed">{question.question_text}</p>
            {question.instructions && (
              <div className="rounded-xl bg-orange-50/60 border border-orange-200 p-3 text-xs text-orange-950">
                <strong>Instructions:</strong> {question.instructions}
              </div>
            )}
          </div>

          {question.code_snippet && (
            <pre className="rounded-xl bg-neutral-900 text-emerald-300 font-mono text-xs p-4 overflow-x-auto">{question.code_snippet}</pre>
          )}

          {question.dataset && (
            <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-3.5 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <div className="font-bold text-indigo-950 flex items-center gap-1.5">
                  <FileSpreadsheet className="w-4 h-4 text-indigo-600" />
                  Attached CSV: <span className="font-mono">{question.dataset.filename}</span> ({question.dataset.row_count} rows)
                </div>
                <button
                  type="button"
                  onClick={() =>
                    downloadFileWithAuth(`/student/analytics/datasets/${question.dataset.id}/download`, question.dataset.filename)
                      .catch((e) => showToast(e.message || 'Download failed', 'error'))
                  }
                  className="inline-flex items-center gap-1 rounded-lg bg-white border border-indigo-200 px-2.5 py-1 font-semibold text-indigo-700 hover:bg-indigo-100"
                >
                  <Download className="w-3 h-3" /> CSV
                </button>
              </div>
              <div className="overflow-x-auto border border-indigo-200/70 rounded-lg bg-white">
                <table className="w-full text-[11px]">
                  <thead className="bg-indigo-50/60">
                    <tr>
                      {(question.dataset.columns_meta || []).map((col: any) => (
                        <th key={col.name} className="text-left px-2 py-1 font-bold text-neutral-800">{col.name}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-neutral-100">
                    {(question.dataset.sample_rows || []).slice(0, 4).map((r: string[], i: number) => (
                      <tr key={i}>
                        {r.map((val, c) => (
                          <td key={c} className="px-2 py-1 font-mono text-neutral-700">{val || 'NaN'}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {(question.example_input || question.example_output) && (
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                <div className="font-bold text-neutral-500 uppercase mb-1">Example Input</div>
                <pre className="font-mono whitespace-pre-wrap">{question.example_input || '(none)'}</pre>
              </div>
              <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                <div className="font-bold text-neutral-500 uppercase mb-1">Expected Output</div>
                <pre className="font-mono whitespace-pre-wrap">{question.example_output || '(chart)'}</pre>
              </div>
            </div>
          )}

          {isObjective && (
            <div className="space-y-3 pt-2">
              <div className="text-xs font-bold uppercase text-neutral-500">Choose Your Answer</div>
              <div className="space-y-2">
                {(question.options || []).map((opt: string) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setSelectedAnswer(opt)}
                    className={`w-full rounded-xl border px-4 py-3 text-left text-xs font-mono transition ${
                      selectedAnswer === opt ? 'border-orange-500 bg-orange-50 font-bold text-orange-950' : 'border-neutral-200 hover:bg-neutral-50'
                    }`}
                  >
                    {opt}
                  </button>
                ))}
              </div>
              <button
                type="button"
                disabled={!selectedAnswer || submitting}
                onClick={handleSubmit}
                className="inline-flex items-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-5 py-2.5 text-xs font-semibold disabled:opacity-50"
              >
                <Send className="w-3.5 h-3.5" /> {submitting ? 'Submitting...' : 'Submit Answer'}
              </button>
              {submitResult && (
                <div className={`rounded-xl border p-3.5 text-xs ${submitResult.is_correct ? 'border-emerald-200 bg-emerald-50 text-emerald-900' : 'border-rose-200 bg-rose-50 text-rose-900'}`}>
                  <div className="font-bold">{submitResult.submission_status}</div>
                  {submitResult.explanation && <p className="mt-1">{submitResult.explanation}</p>}
                </div>
              )}
            </div>
          )}

          {/* Progressive Hints */}
          {question.total_hints > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/40 p-3.5 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-bold text-amber-900 flex items-center gap-1.5">
                  <Lightbulb className="w-4 h-4 text-amber-600" /> Step-by-Step Hints ({(question.revealed_hints || []).length}/{question.total_hints})
                </span>
                {(question.revealed_hints || []).length < question.total_hints && (
                  <button
                    type="button"
                    disabled={revealingHint}
                    onClick={handleRevealHint}
                    className="rounded-lg bg-amber-500 hover:bg-amber-600 text-white px-2.5 py-1 font-semibold"
                  >
                    Reveal Hint {(question.revealed_hints || []).length + 1}
                  </button>
                )}
              </div>
              {(question.revealed_hints || []).map((h: any) => (
                <div key={h.hint_order} className="rounded-lg bg-white border border-amber-200 p-2.5 text-neutral-800">
                  <strong>Hint {h.hint_order}:</strong> {h.hint_text}
                </div>
              ))}
            </div>
          )}

          {/* Curriculum-Safe AI Tutor Drawer */}
          {tutorOpen && (
            <div className="rounded-xl border border-orange-300 bg-orange-50/40 p-3.5 space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-bold text-orange-900 flex items-center gap-1.5"><Bot className="w-4 h-4" /> Beginner AI Tutor</span>
                <button type="button" onClick={() => setTutorOpen(false)}><X className="w-4 h-4 text-neutral-500" /></button>
              </div>
              <form onSubmit={handleAskTutor} className="flex gap-2">
                <input
                  value={tutorPrompt}
                  onChange={(e) => setTutorPrompt(e.target.value)}
                  placeholder="Ask why an error happened or how a concept works..."
                  className="flex-1 rounded-lg border border-orange-200 bg-white px-3 py-1.5 outline-none"
                />
                <button type="submit" disabled={askingTutor} className="rounded-lg bg-orange-600 text-white px-3 py-1.5 font-semibold">
                  {askingTutor ? '...' : 'Ask'}
                </button>
              </form>
              {tutorReply && <div className="rounded-lg bg-white border border-orange-200 p-3 text-neutral-800 whitespace-pre-wrap">{tutorReply}</div>}
            </div>
          )}
        </div>

        {/* Right Panel: Monaco Editor + Output/Charts/Test Cases */}
        {!isObjective && (
          <div className="lg:col-span-7 flex flex-col gap-3">
            <div className="rounded-2xl border border-neutral-800 bg-[#1e1e1e] overflow-hidden shadow-sm">
              <div className="px-4 py-2.5 bg-neutral-900 border-b border-neutral-800 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-mono font-bold text-orange-400">solution.py • Python 3 (NumPy / Pandas / Matplotlib)</span>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setCode(question.starter_code || '')}
                    className="inline-flex items-center gap-1 rounded-lg bg-neutral-800 hover:bg-neutral-700 text-neutral-200 px-2.5 py-1.5 font-semibold"
                  >
                    <RotateCcw className="w-3.5 h-3.5" /> Reset Code
                  </button>
                  <button
                    type="button"
                    disabled={running}
                    onClick={handleRunCode}
                    className="inline-flex items-center gap-1 rounded-lg bg-neutral-700 hover:bg-neutral-600 text-white px-3 py-1.5 font-semibold"
                  >
                    <Play className="w-3.5 h-3.5 text-emerald-400" /> {running ? 'Running...' : 'Run Code'}
                  </button>
                  <button
                    type="button"
                    disabled={testing}
                    onClick={handleRunTests}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white px-3 py-1.5 font-semibold"
                  >
                    <FlaskConical className="w-3.5 h-3.5" /> {testing ? 'Testing...' : 'Run Test Cases'}
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={handleSubmit}
                    className="inline-flex items-center gap-1 rounded-lg bg-orange-600 hover:bg-orange-700 text-white px-3.5 py-1.5 font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" /> {submitting ? 'Submitting...' : 'Submit Solution'}
                  </button>
                </div>
              </div>
              <Editor
                height="340px"
                language="python"
                theme="vs-dark"
                value={code}
                onChange={(val) => setCode(val ?? '')}
                options={{ minimap: { enabled: false }, fontSize: 14, automaticLayout: true, scrollBeyondLastLine: false }}
              />
            </div>

            {/* Bottom Console & Results Panel */}
            <div className="rounded-2xl border border-neutral-200 bg-white shadow-sm overflow-hidden">
              <div className="px-4 py-2 bg-neutral-50 border-b border-neutral-200 flex flex-wrap gap-2 text-xs">
                {[
                  { id: 'output', label: 'Output & Charts', icon: Terminal },
                  { id: 'tests', label: 'Test Cases', icon: FlaskConical },
                  { id: 'stdin', label: 'Custom Input', icon: Terminal },
                  { id: 'submission', label: 'Submission Result', icon: CheckCircle2 },
                ].map((t) => {
                  const Icon = t.icon;
                  return (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setBottomTab(t.id as any)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-semibold ${
                        bottomTab === t.id ? 'bg-orange-600 text-white' : 'text-neutral-600 hover:bg-neutral-200/70'
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" /> {t.label}
                    </button>
                  );
                })}
              </div>

              <div className="p-4 text-xs min-h-[160px] max-h-[260px] overflow-y-auto space-y-3">
                {bottomTab === 'stdin' && (
                  <textarea
                    rows={4}
                    value={stdinInput}
                    onChange={(e) => setStdinInput(e.target.value)}
                    placeholder="Optional standard input (stdin) lines..."
                    className="w-full rounded-xl border border-neutral-300 p-3 font-mono text-xs"
                  />
                )}

                {bottomTab === 'output' && (
                  <div className="space-y-3">
                    {!runResult ? (
                      <p className="text-neutral-500">Click <strong>Run Code</strong> to execute your program and inspect output or charts.</p>
                    ) : (
                      <>
                        {runResult.stdout && (
                          <pre className="rounded-xl bg-neutral-900 text-emerald-300 p-3 font-mono overflow-x-auto">{runResult.stdout}</pre>
                        )}
                        {runResult.friendly_error && (
                          <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
                            <strong>Beginner Hint:</strong> {runResult.friendly_error}
                          </div>
                        )}
                        {runResult.stderr && (
                          <pre className="rounded-xl bg-rose-950 text-rose-200 p-3 font-mono overflow-x-auto">{runResult.stderr}</pre>
                        )}
                        {(runResult.charts || []).map((src: string, idx: number) => (
                          <img key={idx} src={src} alt="Generated Chart" className="max-h-56 rounded-xl border border-neutral-200" />
                        ))}
                      </>
                    )}
                  </div>
                )}

                {bottomTab === 'tests' && (
                  <div className="space-y-2">
                    {!testResult ? (
                      <p className="text-neutral-500">Click <strong>Run Test Cases</strong> to check public test expectations.</p>
                    ) : (
                      <>
                        <div className="font-bold text-neutral-900">
                          Public Tests Passed: {testResult.passed_tests}/{testResult.total_tests}
                          {testResult.hidden_total > 0 && ` • Hidden Tests Passed: ${testResult.hidden_passed}/${testResult.hidden_total}`}
                        </div>
                        {(testResult.results || []).map((r: any) => (
                          <div key={r.case_number} className={`rounded-xl border p-3 ${r.passed ? 'border-emerald-200 bg-emerald-50/50' : 'border-rose-200 bg-rose-50/50'}`}>
                            <div className="font-bold flex items-center gap-1.5">
                              {r.passed ? <CheckCircle2 className="w-4 h-4 text-emerald-600" /> : <XCircle className="w-4 h-4 text-rose-600" />}
                              Case #{r.case_number}: {r.status}
                            </div>
                            {!r.passed && r.expected_output !== undefined && (
                              <div className="mt-1 font-mono text-[11px] text-neutral-700">
                                Expected: {r.expected_output} | Actual: {r.actual_output}
                              </div>
                            )}
                          </div>
                        ))}
                      </>
                    )}
                  </div>
                )}

                {bottomTab === 'submission' && (
                  <div className="space-y-2">
                    {!submitResult ? (
                      <p className="text-neutral-500">Click <strong>Submit Solution</strong> to evaluate all test cases and update your topic mastery.</p>
                    ) : (
                      <div className={`rounded-xl border p-4 space-y-2 ${submitResult.is_correct ? 'border-emerald-200 bg-emerald-50' : 'border-rose-200 bg-rose-50'}`}>
                        <div className="text-sm font-bold">
                          {submitResult.submission_status} ({submitResult.passed_test_cases}/{submitResult.total_test_cases} tests)
                        </div>
                        {submitResult.friendly_error && <p className="text-neutral-700">{submitResult.friendly_error}</p>}
                        {submitResult.mastery_status && (
                          <div className="text-xs font-semibold text-orange-800">
                            Topic Mastery: <span className="uppercase">{submitResult.mastery_status.replace(/_/g, ' ')}</span> — {submitResult.recommended_action}
                          </div>
                        )}
                        {(submitResult.charts || []).map((src: string, idx: number) => (
                          <img key={idx} src={src} alt="Submission Chart" className="max-h-52 rounded-xl border border-neutral-200 bg-white" />
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Feedback Modal */}
      {feedbackOpen && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form onSubmit={handleSubmitFeedback} className="bg-white rounded-2xl border border-neutral-200 max-w-md w-full p-5 space-y-4 text-xs shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-neutral-900">Share Exercise Feedback</h3>
              <button type="button" onClick={() => setFeedbackOpen(false)}><X className="w-4 h-4 text-neutral-500" /></button>
            </div>
            <select value={feedbackCategory} onChange={(e) => setFeedbackCategory(e.target.value)} className="w-full rounded-xl border border-neutral-300 px-3 py-2">
              {FEEDBACK_CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
            <textarea
              rows={3}
              value={feedbackComment}
              onChange={(e) => setFeedbackComment(e.target.value)}
              placeholder="Optional note for your instructor..."
              className="w-full rounded-xl border border-neutral-300 p-3"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setFeedbackOpen(false)} className="rounded-xl border border-neutral-200 px-4 py-2 font-semibold">Cancel</button>
              <button type="submit" className="rounded-xl bg-orange-600 text-white px-4 py-2 font-semibold">Submit Feedback</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
