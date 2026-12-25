import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import Editor from '@monaco-editor/react';
import {
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Code2,
  Eraser,
  FlaskConical,
  Lightbulb,
  Maximize2,
  Minimize2,
  Play,
  RotateCcw,
  Send,
  Terminal,
  XCircle,
} from 'lucide-react';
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
  public_test_cases: { case_number: number; input_data: string; expected_output: string }[];
  total_test_cases: number;
  hidden_test_cases_count: number;
  total_hints: number;
  revealed_hints: { hint_order: number; hint_text: string }[];
}

export const StudentPracticeWorkspacePage: React.FC = () => {
  const { questionId } = useParams<{ questionId: string }>();
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [loading, setLoading] = useState(true);
  const [question, setQuestion] = useState<WorkspaceQuestion | null>(null);
  const [code, setCode] = useState('');
  const [completionStatus, setCompletionStatus] = useState<string>('not_started');
  const [attemptsCount, setAttemptsCount] = useState<number>(0);

  const [leftCollapsed, setLeftCollapsed] = useState(false);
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

  useEffect(() => {
    if (!questionId) return;
    setLoading(true);
    apiRequest<any>(`/student/practice/questions/${questionId}`)
      .then((res) => {
        setQuestion(res.question);
        setCode(res.attempt?.saved_code ?? res.question.starter_code ?? '# Write your Python solution here\n');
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

  const handleFormat = () => {
    const formatted = code
      .replace(/\r\n/g, '\n')
      .replace(/\t/g, '    ')
      .split('\n')
      .map((ln) => ln.replace(/\s+$/, ''))
      .join('\n');
    setCode(formatted);
    showToast('Code formatted (4-space indentation).', 'success');
  };

  const handleRunCode = async () => {
    if (!question || !code.trim()) {
      showToast('Write Python code before running.', 'error');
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
      showToast('Write Python code before testing.', 'error');
      return;
    }
    setTesting(true);
    setBottomCollapsed(false);
    setBottomTab('tests');
    try {
      const res = await apiRequest<any>(`/student/practice/questions/${question.id}/test`, {
        method: 'POST',
        body: JSON.stringify({ code, language: 'python' }),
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
      showToast('Write Python code before submitting.', 'error');
      return;
    }
    setSubmitting(true);
    setBottomCollapsed(false);
    setBottomTab('submission');
    try {
      const res = await apiRequest<any>(`/student/practice/questions/${question.id}/submit`, {
        method: 'POST',
        body: JSON.stringify({ code, language: 'python' }),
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

  if (loading) return <LoadingSpinner label="Loading Practice Workspace..." />;
  if (!question) return null;

  return (
    <div className="space-y-3">
      {/* Top Bar */}
      <div className="rounded-2xl bg-white border border-neutral-200 px-4 py-3 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => navigate('/student/practice')}
            className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 hover:bg-neutral-50 px-3 py-1.5 text-xs font-semibold text-neutral-700"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back
          </button>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-base sm:text-lg font-bold text-neutral-900 truncate">{question.title}</h1>
              <span className="px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 text-[11px] font-semibold">
                {question.topic}
              </span>
              <span className="px-2 py-0.5 rounded-full bg-neutral-100 text-neutral-700 text-[11px] font-semibold capitalize">
                {question.difficulty}
              </span>
              <span
                className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                  completionStatus === 'completed'
                    ? 'bg-emerald-100 text-emerald-700'
                    : completionStatus === 'in_progress'
                    ? 'bg-amber-100 text-amber-800'
                    : 'bg-neutral-100 text-neutral-600'
                }`}
              >
                {completionStatus === 'completed' ? 'Completed' : completionStatus === 'in_progress' ? 'In Progress' : 'Not Started'}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setLeftCollapsed((c) => !c)}
            className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 px-3 py-1.5 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
          >
            {leftCollapsed ? <Maximize2 className="w-3.5 h-3.5" /> : <Minimize2 className="w-3.5 h-3.5" />}
            {leftCollapsed ? 'Show Problem' : 'Collapse Problem'}
          </button>
          <button
            type="button"
            disabled={running}
            onClick={handleRunCode}
            className="inline-flex items-center gap-1.5 rounded-xl border border-orange-300 bg-orange-50 hover:bg-orange-100 text-orange-700 px-3.5 py-1.5 text-xs font-semibold disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" /> {running ? 'Running...' : 'Run Code'}
          </button>
          <button
            type="button"
            disabled={testing}
            onClick={handleRunTests}
            className="inline-flex items-center gap-1.5 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-3.5 py-1.5 text-xs font-semibold disabled:opacity-50"
          >
            <FlaskConical className="w-3.5 h-3.5" /> {testing ? 'Testing...' : 'Run Test Cases'}
          </button>
          <button
            type="button"
            disabled={submitting}
            onClick={handleSubmit}
            className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-1.5 text-xs font-semibold shadow-sm disabled:opacity-50"
          >
            <Send className="w-3.5 h-3.5" /> {submitting ? 'Submitting...' : 'Submit Solution'}
          </button>
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 items-start">
        {/* LEFT PANEL: Problem Statement & Progressive Hints */}
        {!leftCollapsed && (
          <div className="lg:col-span-5 rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-4 max-h-[680px] overflow-y-auto">
            <div>
              <h2 className="text-sm font-bold uppercase tracking-wider text-orange-600">Problem Statement</h2>
              <p className="text-sm text-neutral-800 mt-1.5 whitespace-pre-wrap leading-relaxed">{question.description}</p>
            </div>

            {question.input_format && (
              <div>
                <h3 className="text-xs font-bold uppercase text-neutral-500">Input Format</h3>
                <p className="text-xs text-neutral-700 mt-1 whitespace-pre-wrap">{question.input_format}</p>
              </div>
            )}

            {question.output_format && (
              <div>
                <h3 className="text-xs font-bold uppercase text-neutral-500">Output Format</h3>
                <p className="text-xs text-neutral-700 mt-1 whitespace-pre-wrap">{question.output_format}</p>
              </div>
            )}

            {question.constraints && (
              <div>
                <h3 className="text-xs font-bold uppercase text-neutral-500">Constraints</h3>
                <p className="text-xs font-mono text-neutral-700 mt-1 whitespace-pre-wrap">{question.constraints}</p>
              </div>
            )}

            {(question.example_input || question.example_output) && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                  <div className="text-[11px] font-bold uppercase text-neutral-500 mb-1">Example Input</div>
                  <pre className="text-xs font-mono text-neutral-900 whitespace-pre-wrap">{question.example_input || '(none)'}</pre>
                </div>
                <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                  <div className="text-[11px] font-bold uppercase text-neutral-500 mb-1">Example Output</div>
                  <pre className="text-xs font-mono text-neutral-900 whitespace-pre-wrap">{question.example_output || '(none)'}</pre>
                </div>
              </div>
            )}

            {question.explanation && (
              <div className="rounded-xl bg-orange-50/70 border border-orange-200 p-3 text-xs text-neutral-800">
                <div className="font-bold text-orange-800 mb-0.5">Explanation</div>
                <p className="whitespace-pre-wrap">{question.explanation}</p>
              </div>
            )}

            {/* Progressive Hints */}
            {question.total_hints > 0 && (
              <div className="border-t border-neutral-200 pt-3 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase text-neutral-600 flex items-center gap-1.5">
                    <Lightbulb className="w-4 h-4 text-orange-600" />
                    Hints ({question.revealed_hints.length} / {question.total_hints} revealed)
                  </span>
                  {question.revealed_hints.length < question.total_hints && (
                    <button
                      type="button"
                      disabled={revealingHint}
                      onClick={handleRevealHint}
                      className="rounded-lg bg-orange-50 hover:bg-orange-100 border border-orange-200 px-3 py-1 text-xs font-semibold text-orange-700"
                    >
                      {revealingHint ? 'Revealing...' : `Reveal Hint ${question.revealed_hints.length + 1}`}
                    </button>
                  )}
                </div>

                {question.revealed_hints.map((h) => (
                  <div key={h.hint_order} className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-neutral-800">
                    <span className="font-bold text-amber-800">Hint {h.hint_order}: </span>
                    {h.hint_text}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* RIGHT PANEL: Monaco Editor + Bottom Execution Tabs */}
        <div className={`${leftCollapsed ? 'lg:col-span-12' : 'lg:col-span-7'} space-y-3`}>
          <div className="rounded-2xl bg-white border border-neutral-200 overflow-hidden shadow-sm">
            <div className="px-4 py-2 bg-[#1F2937] text-white flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-mono flex items-center gap-1.5">
                <Code2 className="w-4 h-4 text-orange-400" /> solution.py
              </span>
              <div className="flex flex-wrap items-center gap-1.5">
                <button type="button" onClick={handleFormat} className="px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20">
                  Format
                </button>
                <button
                  type="button"
                  onClick={() => setCode('')}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20"
                >
                  <Eraser className="w-3 h-3" /> Clear
                </button>
                <button
                  type="button"
                  onClick={() => setCode(question.starter_code || '# Write your Python solution here\n')}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20"
                >
                  <RotateCcw className="w-3 h-3" /> Reset Code
                </button>
              </div>
            </div>

            <Editor
              height={bottomCollapsed ? '520px' : '360px'}
              defaultLanguage="python"
              theme="vs-dark"
              value={code}
              onChange={(val) => setCode(val ?? '')}
              options={{
                minimap: { enabled: false },
                fontSize: 13,
                lineNumbers: 'on',
                tabSize: 4,
                insertSpaces: true,
                autoIndent: 'full',
                scrollBeyondLastLine: false,
                wordWrap: 'on',
                padding: { top: 10, bottom: 10 },
                automaticLayout: true,
              }}
            />
          </div>

          {/* BOTTOM PANEL: Execution Results */}
          <div className="rounded-2xl bg-white border border-neutral-200 shadow-sm overflow-hidden">
            <div className="px-4 py-2 bg-neutral-50 border-b border-neutral-200 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1">
                {(
                  [
                    { id: 'stdin', label: 'Custom Input' },
                    { id: 'output', label: 'Output' },
                    { id: 'tests', label: 'Test Cases' },
                    { id: 'submission', label: 'Submission Results' },
                  ] as const
                ).map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => {
                      setBottomTab(t.id);
                      setBottomCollapsed(false);
                    }}
                    className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                      bottomTab === t.id ? 'bg-orange-600 text-white' : 'text-neutral-600 hover:bg-neutral-200'
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={() => setBottomCollapsed((c) => !c)}
                className="text-xs font-semibold text-neutral-600 inline-flex items-center gap-1"
              >
                {bottomCollapsed ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                {bottomCollapsed ? 'Expand' : 'Collapse'}
              </button>
            </div>

            {!bottomCollapsed && (
              <div className="p-4 min-h-[180px] max-h-[300px] overflow-y-auto text-xs">
                {bottomTab === 'stdin' && (
                  <div className="space-y-2">
                    <label className="block font-semibold text-neutral-700">Custom Input (stdin)</label>
                    <textarea
                      rows={4}
                      value={stdinInput}
                      onChange={(e) => setStdinInput(e.target.value)}
                      placeholder="Enter test input lines before clicking Run Code..."
                      className="w-full rounded-xl border border-neutral-300 font-mono text-xs p-3"
                    />
                  </div>
                )}

                {bottomTab === 'output' && (
                  <div className="space-y-2">
                    {!runOutput ? (
                      <p className="text-neutral-500">Click &quot;Run Code&quot; to see your program&apos;s output and runtime.</p>
                    ) : (
                      <>
                        <div className="flex items-center justify-between">
                          <span className="font-semibold flex items-center gap-1.5">
                            <Terminal className="w-4 h-4 text-orange-600" /> Status: {runOutput.status}
                          </span>
                          <span className="font-mono text-neutral-500">{runOutput.execution_time_ms} ms</span>
                        </div>
                        {runOutput.stderr && (
                          <pre className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-rose-800 font-mono whitespace-pre-wrap">
                            {runOutput.stderr}
                          </pre>
                        )}
                        <pre className="rounded-xl bg-neutral-900 text-emerald-300 p-3 font-mono whitespace-pre-wrap">
                          {runOutput.stdout || '(no output printed)'}
                        </pre>
                      </>
                    )}
                  </div>
                )}

                {bottomTab === 'tests' && (
                  <div className="space-y-2.5">
                    {!testResults ? (
                      <p className="text-neutral-500">
                        Click &quot;Run Test Cases&quot; to check your solution against public sample tests.
                      </p>
                    ) : (
                      <>
                        <div className="flex items-center justify-between font-bold">
                          <span>
                            Test Cases: {testResults.passed_test_cases} / {testResults.total_test_cases} Passed ({testResults.status})
                          </span>
                          <span className="font-mono text-neutral-500">{testResults.execution_time_ms} ms</span>
                        </div>
                        {(testResults.results || []).map((tc: any) => (
                          <div
                            key={tc.case_number}
                            className={`rounded-xl border p-3 space-y-1 ${
                              tc.passed ? 'bg-emerald-50 border-emerald-200' : 'bg-rose-50 border-rose-200'
                            }`}
                          >
                            <div className="flex items-center justify-between font-bold">
                              <span className="inline-flex items-center gap-1">
                                {tc.passed ? (
                                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                                ) : (
                                  <XCircle className="w-3.5 h-3.5 text-rose-600" />
                                )}
                                Test Case {tc.case_number} {tc.is_hidden ? '(Hidden)' : ''} — {tc.status}
                              </span>
                              <span className="font-mono text-[11px]">{tc.execution_time_ms} ms</span>
                            </div>
                            {!tc.is_hidden && (
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 font-mono text-[11px] pt-1">
                                <div>Expected: {tc.expected_output}</div>
                                <div>Actual: {tc.actual_output}</div>
                              </div>
                            )}
                            {tc.error_message && <div className="font-mono text-rose-700">{tc.error_message}</div>}
                          </div>
                        ))}
                      </>
                    )}
                  </div>
                )}

                {bottomTab === 'submission' && (
                  <div className="space-y-2.5">
                    {!submitResult ? (
                      <p className="text-neutral-500">
                        Click &quot;Submit Solution&quot; to evaluate against all public and hidden test cases.
                      </p>
                    ) : (
                      <>
                        <div
                          className={`rounded-xl border p-3 flex items-center justify-between ${
                            submitResult.submission_status === 'Accepted'
                              ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                              : 'bg-rose-50 border-rose-200 text-rose-900'
                          }`}
                        >
                          <div>
                            <div className="text-sm font-bold">{submitResult.submission_status}</div>
                            <div className="text-xs">
                              {submitResult.passed_test_cases} / {submitResult.total_test_cases} Test Cases Passed • Attempts: {submitResult.attempts_count}
                            </div>
                          </div>
                          <span className="font-mono font-bold">{submitResult.execution_time_ms} ms</span>
                        </div>
                        {submitResult.error_message && (
                          <pre className="rounded-xl bg-rose-50 border border-rose-200 p-2.5 text-rose-800 font-mono whitespace-pre-wrap">
                            {submitResult.error_message}
                          </pre>
                        )}
                      </>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
