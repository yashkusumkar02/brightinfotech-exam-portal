import React, { useMemo, useState } from 'react';
import Editor from '@monaco-editor/react';
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Code2,
  Eraser,
  FlaskConical,
  Lightbulb,
  Maximize2,
  MessageSquareWarning,
  Minimize2,
  Moon,
  Play,
  RotateCcw,
  Send,
  Sun,
  Terminal,
  XCircle,
} from 'lucide-react';

export interface CodingTestCaseView {
  case_number?: number;
  input?: string;
  input_data?: string;
  expected_output?: string;
  actual_output?: string;
  passed?: boolean;
  status?: string;
  is_hidden?: boolean;
  visibility?: string;
  error_message?: string;
  execution_time_ms?: number;
}

export interface CodingWorkspaceRunResult {
  status: string;
  stdout: string;
  stderr?: string;
  execution_time_ms: number;
}

export interface CodingWorkspaceProps {
  mode: 'practice' | 'exam';
  title: string;
  questionLabel?: string;
  language?: string;
  topic?: string;
  difficulty?: string;
  statusBadge?: { label: string; tone: 'emerald' | 'amber' | 'neutral' | 'indigo' };
  description: string;
  inputFormat?: string | null;
  outputFormat?: string | null;
  constraints?: string | null;
  exampleInput?: string | null;
  exampleOutput?: string | null;
  explanation?: string | null;
  allowedConcepts?: string[];
  publicTestCases?: CodingTestCaseView[];
  hiddenTestCasesCount?: number;
  totalHints?: number;
  revealedHints?: { hint_order: number; hint_text: string }[];
  onRevealHint?: () => void;
  revealingHint?: boolean;
  code: string;
  starterCode?: string | null;
  onChangeCode: (next: string) => void;
  stdinInput: string;
  onChangeStdin: (next: string) => void;
  onRunCode: () => Promise<void> | void;
  onRunTests?: () => Promise<void> | void;
  onSubmitCode: () => Promise<void> | void;
  running?: boolean;
  testing?: boolean;
  submitting?: boolean;
  submitLabel?: string;
  runOutput?: CodingWorkspaceRunResult | null;
  testResults?: {
    status?: string;
    passed_tests?: number;
    passed_test_cases?: number;
    total_tests?: number;
    total_test_cases?: number;
    hidden_evaluated?: boolean;
    hidden_total_tests?: number;
    execution_time_ms?: number;
    results?: CodingTestCaseView[];
    public_test_results?: CodingTestCaseView[];
  } | null;
  submitResult?: {
    submission_status?: string;
    passed_test_cases?: number;
    total_test_cases?: number;
    attempts_count?: number;
    execution_time_ms?: number;
    error_message?: string | null;
    summary_text?: string;
  } | null;
  bottomTab: 'stdin' | 'output' | 'tests' | 'submission';
  onChangeBottomTab: (tab: 'stdin' | 'output' | 'tests' | 'submission') => void;
  bottomCollapsed: boolean;
  onToggleBottomCollapsed: () => void;
  onFormatToast?: (msg: string) => void;
  onOpenFeedback?: () => void;
  onBack?: () => void;
  onCopyPasteBlocked?: (type: 'copy_attempt' | 'paste_attempt' | 'cut_attempt') => void;
  restrictCopyPaste?: boolean;
  heightClassName?: string;
}

const MONACO_LANG_MAP: Record<string, string> = {
  python: 'python',
  java: 'java',
  c: 'c',
  cpp: 'cpp',
  javascript: 'javascript',
};

export const CodingWorkspace: React.FC<CodingWorkspaceProps> = ({
  mode,
  title,
  questionLabel,
  language = 'python',
  topic,
  difficulty,
  statusBadge,
  description,
  inputFormat,
  outputFormat,
  constraints,
  exampleInput,
  exampleOutput,
  explanation,
  allowedConcepts = [],
  publicTestCases = [],
  hiddenTestCasesCount = 0,
  totalHints = 0,
  revealedHints = [],
  onRevealHint,
  revealingHint = false,
  code,
  starterCode,
  onChangeCode,
  stdinInput,
  onChangeStdin,
  onRunCode,
  onRunTests,
  onSubmitCode,
  running = false,
  testing = false,
  submitting = false,
  submitLabel,
  runOutput,
  testResults,
  submitResult,
  bottomTab,
  onChangeBottomTab,
  bottomCollapsed,
  onToggleBottomCollapsed,
  onFormatToast,
  onOpenFeedback,
  onBack,
  onCopyPasteBlocked,
  restrictCopyPaste = false,
  heightClassName,
}) => {
  const [leftCollapsed, setLeftCollapsed] = useState(false);
  const [workspaceFullscreen, setWorkspaceFullscreen] = useState(false);
  const [fontSize, setFontSize] = useState(14);
  const [editorTheme, setEditorTheme] = useState<'vs-dark' | 'vs'>('vs-dark');

  const monacoLanguage = useMemo(
    () => MONACO_LANG_MAP[(language || 'python').toLowerCase()] || 'python',
    [language],
  );

  const normalizedTestRows: CodingTestCaseView[] = useMemo(() => {
    if (testResults?.results && testResults.results.length > 0) return testResults.results;
    if (testResults?.public_test_results && testResults.public_test_results.length > 0) {
      return testResults.public_test_results;
    }
    return [];
  }, [testResults]);

  const passedCount = testResults?.passed_test_cases ?? testResults?.passed_tests ?? 0;
  const totalCount = testResults?.total_test_cases ?? testResults?.total_tests ?? normalizedTestRows.length;

  const handleFormatCode = () => {
    const formatted = code
      .replace(/\r\n/g, '\n')
      .replace(/\t/g, '    ')
      .split('\n')
      .map((ln) => ln.replace(/\s+$/, ''))
      .join('\n');
    onChangeCode(formatted);
    onFormatToast?.('Code formatted (4-space indentation).');
  };

  const resetTemplate = starterCode || '# Write your code here\n';

  const containerCls = workspaceFullscreen
    ? 'fixed inset-0 z-[70] bg-neutral-100 p-3 flex flex-col gap-2.5 overflow-hidden'
    : 'flex flex-col gap-2.5';

  const splitHeight = workspaceFullscreen
    ? 'flex-1 min-h-0'
    : heightClassName || 'min-h-[600px] lg:h-[calc(100vh-195px)]';

  return (
    <div className={containerCls} data-testid="coding-workspace">
      {/* Top Action Toolbar */}
      <div className="rounded-2xl bg-white border border-neutral-200 px-3.5 py-2.5 shadow-sm flex flex-wrap items-center justify-between gap-2.5 flex-shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          {onBack && (
            <button
              type="button"
              onClick={onBack}
              className="rounded-xl border border-neutral-200 hover:bg-neutral-50 px-2.5 py-1.5 text-xs font-semibold text-neutral-700"
            >
              Back
            </button>
          )}
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              {questionLabel && (
                <span className="px-2 py-0.5 rounded-lg bg-slate-900 text-white text-[11px] font-bold">
                  {questionLabel}
                </span>
              )}
              <h2 className="text-sm sm:text-base font-bold text-neutral-900 truncate max-w-[360px]">
                {title}
              </h2>
              <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 text-[11px] font-bold uppercase">
                {language}
              </span>
              {topic && (
                <span className="px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 text-[11px] font-semibold">
                  {topic}
                </span>
              )}
              {difficulty && (
                <span className="px-2 py-0.5 rounded-full bg-neutral-100 text-neutral-700 text-[11px] font-semibold capitalize">
                  {difficulty}
                </span>
              )}
              {statusBadge && (
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                    statusBadge.tone === 'emerald'
                      ? 'bg-emerald-100 text-emerald-700'
                      : statusBadge.tone === 'amber'
                      ? 'bg-amber-100 text-amber-800'
                      : statusBadge.tone === 'indigo'
                      ? 'bg-indigo-100 text-indigo-700'
                      : 'bg-neutral-100 text-neutral-600'
                  }`}
                >
                  {statusBadge.label}
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setLeftCollapsed((v) => !v)}
            className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 px-2.5 py-1.5 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
            title={leftCollapsed ? 'Show problem statement' : 'Hide problem statement'}
          >
            {leftCollapsed ? <Maximize2 className="w-3.5 h-3.5" /> : <Minimize2 className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">{leftCollapsed ? 'Show Problem' : 'Focus Code'}</span>
          </button>

          <button
            type="button"
            onClick={() => setWorkspaceFullscreen((v) => !v)}
            className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 px-2.5 py-1.5 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
            title="Toggle full-screen coding workspace"
          >
            {workspaceFullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
            <span className="hidden md:inline">{workspaceFullscreen ? 'Exit Expanded' : 'Full Screen'}</span>
          </button>

          {mode === 'practice' && onOpenFeedback && (
            <button
              type="button"
              onClick={onOpenFeedback}
              className="inline-flex items-center gap-1 rounded-xl border border-amber-200 bg-amber-50 hover:bg-amber-100 px-2.5 py-1.5 text-xs font-semibold text-amber-800"
            >
              <MessageSquareWarning className="w-3.5 h-3.5" /> Report Issue
            </button>
          )}

          <button
            type="button"
            disabled={running}
            onClick={() => void onRunCode()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-orange-300 bg-orange-50 hover:bg-orange-100 text-orange-700 px-3 py-1.5 text-xs font-semibold disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" /> {running ? 'Running...' : 'Run Code'}
          </button>

          {onRunTests && (
            <button
              type="button"
              disabled={testing}
              onClick={() => void onRunTests()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-3 py-1.5 text-xs font-semibold disabled:opacity-50"
            >
              <FlaskConical className="w-3.5 h-3.5" /> {testing ? 'Testing...' : 'Run Tests'}
            </button>
          )}

          <button
            type="button"
            disabled={submitting}
            onClick={() => void onSubmitCode()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-3.5 py-1.5 text-xs font-semibold shadow-sm disabled:opacity-50"
          >
            <Send className="w-3.5 h-3.5" />
            {submitting ? 'Submitting...' : submitLabel || (mode === 'practice' ? 'Submit Solution' : 'Save & Evaluate')}
          </button>
        </div>
      </div>

      {/* Main 3-Panel Split Workspace */}
      <div className={`grid grid-cols-1 lg:grid-cols-12 gap-3 ${splitHeight}`}>
        {/* LEFT PANEL: Problem Specification */}
        {!leftCollapsed && (
          <div className="lg:col-span-5 rounded-2xl bg-white border border-neutral-200 p-4 sm:p-5 shadow-sm overflow-y-auto h-full space-y-4">
            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-orange-600">Problem Statement</h3>
              <p className="text-sm text-neutral-800 mt-1.5 whitespace-pre-wrap leading-relaxed">{description}</p>
            </div>

            {allowedConcepts.length > 0 && (
              <div>
                <h4 className="text-[11px] font-bold uppercase tracking-wider text-neutral-500 mb-1.5">
                  Allowed Concepts
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {allowedConcepts.map((c) => (
                    <span
                      key={c}
                      className="px-2 py-0.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-medium"
                    >
                      {c}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {inputFormat && (
              <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                <h4 className="text-[11px] font-bold uppercase text-neutral-500">Input Format</h4>
                <p className="text-xs text-neutral-800 mt-1 whitespace-pre-wrap leading-relaxed">{inputFormat}</p>
              </div>
            )}

            {outputFormat && (
              <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                <h4 className="text-[11px] font-bold uppercase text-neutral-500">Output Format</h4>
                <p className="text-xs text-neutral-800 mt-1 whitespace-pre-wrap leading-relaxed">{outputFormat}</p>
              </div>
            )}

            {constraints && (
              <div>
                <h4 className="text-[11px] font-bold uppercase text-neutral-500">Constraints</h4>
                <p className="text-xs font-mono text-neutral-700 mt-1 whitespace-pre-wrap">{constraints}</p>
              </div>
            )}

            {(exampleInput || exampleOutput) && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-[11px] font-bold uppercase text-neutral-500">Sample Input</span>
                    <button
                      type="button"
                      onClick={() => {
                        onChangeStdin(exampleInput || '');
                        onChangeBottomTab('stdin');
                      }}
                      className="text-[10px] font-semibold text-orange-600 hover:underline"
                    >
                      Use Input
                    </button>
                  </div>
                  <pre className="text-xs font-mono text-neutral-900 whitespace-pre-wrap">{exampleInput || '(none)'}</pre>
                </div>
                <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                  <div className="text-[11px] font-bold uppercase text-neutral-500 mb-1">Sample Output</div>
                  <pre className="text-xs font-mono text-neutral-900 whitespace-pre-wrap">{exampleOutput || '(none)'}</pre>
                </div>
              </div>
            )}

            {explanation && (
              <div className="rounded-xl bg-orange-50/70 border border-orange-200 p-3">
                <h4 className="text-[11px] font-bold uppercase text-orange-700">Explanation</h4>
                <p className="text-xs text-neutral-800 mt-1 whitespace-pre-wrap">{explanation}</p>
              </div>
            )}

            {publicTestCases.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[11px] font-bold uppercase text-neutral-500">
                  Public Test Cases ({publicTestCases.length})
                  {hiddenTestCasesCount > 0 ? ` • Hidden: ${hiddenTestCasesCount}` : ''}
                </h4>
                {publicTestCases.map((tc, i) => {
                  const inp = tc.input_data ?? tc.input ?? '';
                  return (
                    <div
                      key={tc.case_number ?? i}
                      className="rounded-xl bg-neutral-50 border border-neutral-200 p-2.5 space-y-1.5 text-xs font-mono"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-bold text-neutral-500 uppercase">Sample #{i + 1}</span>
                        <button
                          type="button"
                          onClick={() => {
                            onChangeStdin(inp);
                            onChangeBottomTab('stdin');
                          }}
                          className="text-[10px] font-sans font-semibold px-2 py-0.5 rounded bg-orange-100 text-orange-700 hover:bg-orange-200"
                        >
                          Load into Stdin
                        </button>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <div>
                          <span className="text-[10px] font-bold text-neutral-500 uppercase">Input #{i + 1}</span>
                          <pre className="whitespace-pre-wrap text-neutral-900 mt-0.5">{inp || '(empty)'}</pre>
                        </div>
                        <div>
                          <span className="text-[10px] font-bold text-neutral-500 uppercase">Expected Output</span>
                          <pre className="whitespace-pre-wrap text-neutral-900 mt-0.5">{tc.expected_output}</pre>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {mode === 'practice' && (totalHints > 0 || revealedHints.length > 0) && (
              <div className="pt-3 border-t border-neutral-100 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-neutral-700 inline-flex items-center gap-1.5">
                    <Lightbulb className="w-3.5 h-3.5 text-amber-500" />
                    Hints ({revealedHints.length}/{totalHints})
                  </span>
                  {onRevealHint && revealedHints.length < totalHints && (
                    <button
                      type="button"
                      disabled={revealingHint}
                      onClick={onRevealHint}
                      className="text-xs font-semibold text-orange-600 hover:underline disabled:opacity-50"
                    >
                      {revealingHint ? 'Revealing...' : `Reveal Hint ${revealedHints.length + 1}`}
                    </button>
                  )}
                </div>
                {revealedHints.map((h) => (
                  <div key={h.hint_order} className="rounded-xl bg-amber-50 border border-amber-200 p-2.5 text-xs text-amber-900">
                    <span className="font-bold">Hint {h.hint_order}: </span>
                    {h.hint_text}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* RIGHT COLUMN: Monaco Editor + Bottom Console Tabs */}
        <div
          className={`${leftCollapsed ? 'lg:col-span-12' : 'lg:col-span-7'} flex flex-col gap-2.5 h-full min-h-[520px]`}
          onCopy={(e) => {
            if (restrictCopyPaste && mode === 'exam') {
              e.preventDefault();
              onCopyPasteBlocked?.('copy_attempt');
            }
          }}
          onPaste={(e) => {
            if (restrictCopyPaste && mode === 'exam') {
              e.preventDefault();
              onCopyPasteBlocked?.('paste_attempt');
            }
          }}
          onCut={(e) => {
            if (restrictCopyPaste && mode === 'exam') {
              e.preventDefault();
              onCopyPasteBlocked?.('cut_attempt');
            }
          }}
        >
          {/* Monaco Editor Container */}
          <div className="rounded-2xl bg-[#1e1e1e] border border-neutral-800 shadow-sm overflow-hidden flex flex-col flex-1 min-h-[260px]">
            <div className="px-3.5 py-2 bg-[#252526] border-b border-neutral-700 flex flex-wrap items-center justify-between gap-2 text-xs text-neutral-300 flex-shrink-0">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <Code2 className="w-3.5 h-3.5 text-orange-400" />
                main.{language === 'javascript' ? 'js' : language === 'cpp' ? 'cpp' : language === 'java' ? 'java' : language === 'c' ? 'c' : 'py'}
              </span>
              <div className="flex flex-wrap items-center gap-1.5">
                <div className="inline-flex items-center rounded-lg border border-neutral-600 bg-neutral-800 overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setFontSize((f) => Math.max(12, f - 1))}
                    className="px-2 py-0.5 hover:bg-neutral-700 text-[11px]"
                    title="Decrease editor font size"
                  >
                    A-
                  </button>
                  <span className="px-1.5 text-[11px] font-mono text-neutral-400">{fontSize}px</span>
                  <button
                    type="button"
                    onClick={() => setFontSize((f) => Math.min(20, f + 1))}
                    className="px-2 py-0.5 hover:bg-neutral-700 text-[11px]"
                    title="Increase editor font size"
                  >
                    A+
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() => setEditorTheme((t) => (t === 'vs-dark' ? 'vs' : 'vs-dark'))}
                  className="inline-flex items-center gap-1 rounded-lg bg-neutral-700 hover:bg-neutral-600 px-2 py-1 text-[11px]"
                  title="Toggle Editor Theme"
                >
                  {editorTheme === 'vs-dark' ? <Sun className="w-3 h-3" /> : <Moon className="w-3 h-3" />}
                  {editorTheme === 'vs-dark' ? 'Light' : 'Dark'}
                </button>

                <button
                  type="button"
                  onClick={handleFormatCode}
                  className="inline-flex items-center gap-1 rounded-lg bg-neutral-700 hover:bg-neutral-600 px-2 py-1 text-[11px]"
                >
                  Format
                </button>
                <button
                  type="button"
                  onClick={() => onChangeCode('')}
                  className="inline-flex items-center gap-1 rounded-lg bg-neutral-700 hover:bg-neutral-600 px-2 py-1 text-[11px]"
                >
                  <Eraser className="w-3 h-3" /> Clear
                </button>
                <button
                  type="button"
                  onClick={() => onChangeCode(resetTemplate)}
                  className="inline-flex items-center gap-1 rounded-lg bg-neutral-700 hover:bg-neutral-600 px-2 py-1 text-[11px]"
                >
                  <RotateCcw className="w-3 h-3" /> Reset
                </button>
              </div>
            </div>

            <div className="flex-1 min-h-[220px]">
              <Editor
                height="100%"
                language={monacoLanguage}
                theme={editorTheme}
                value={code}
                onChange={(val) => onChangeCode(val ?? '')}
                options={{
                  minimap: { enabled: false },
                  fontSize,
                  automaticLayout: true,
                  tabSize: 4,
                  insertSpaces: true,
                  scrollBeyondLastLine: false,
                  lineNumbers: 'on',
                  wordWrap: 'on',
                }}
              />
            </div>
          </div>

          {/* BOTTOM PANEL: Custom Input, Output, Test Cases, Submission */}
          <div className="rounded-2xl bg-white border border-neutral-200 shadow-sm overflow-hidden flex-shrink-0">
            <div className="px-3.5 py-2 bg-neutral-50 border-b border-neutral-200 flex items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1">
                {(['stdin', 'output', 'tests', 'submission'] as const).map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => {
                      onChangeBottomTab(tab);
                      if (bottomCollapsed) onToggleBottomCollapsed();
                    }}
                    className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-colors ${
                      bottomTab === tab && !bottomCollapsed
                        ? 'bg-orange-600 text-white'
                        : 'text-neutral-600 hover:bg-neutral-200/70'
                    }`}
                  >
                    {tab === 'stdin'
                      ? 'Custom Input'
                      : tab === 'output'
                      ? 'Output'
                      : tab === 'tests'
                      ? 'Public Test Cases'
                      : 'Submission Results'}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={onToggleBottomCollapsed}
                className="p-1 rounded-lg hover:bg-neutral-200 text-neutral-600"
                title={bottomCollapsed ? 'Expand console panel' : 'Collapse console panel'}
              >
                {bottomCollapsed ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>
            </div>

            {!bottomCollapsed && (
              <div className="p-3.5 max-h-56 overflow-y-auto text-xs">
                {bottomTab === 'stdin' && (
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <label className="font-semibold text-neutral-700">Standard Input (stdin)</label>
                      {exampleInput && (
                        <button
                          type="button"
                          onClick={() => onChangeStdin(exampleInput)}
                          className="text-[11px] font-semibold text-orange-600 hover:underline"
                        >
                          Load Sample Input
                        </button>
                      )}
                    </div>
                    <textarea
                      rows={4}
                      value={stdinInput}
                      onChange={(e) => onChangeStdin(e.target.value)}
                      placeholder="Enter test input lines..."
                      className="w-full rounded-xl border border-neutral-200 bg-neutral-50 px-3 py-2 font-mono text-xs text-neutral-900 focus:outline-none focus:border-orange-500"
                    />
                  </div>
                )}

                {bottomTab === 'output' && (
                  <div className="space-y-2">
                    {!runOutput ? (
                      <p className="text-neutral-500">Click &quot;Run Code&quot; to test your code with your Custom Input.</p>
                    ) : (
                      <>
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-neutral-800 inline-flex items-center gap-1.5">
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
                        Run tests or submit your code to check against public sample test cases.
                      </p>
                    ) : (
                      <>
                        <div className="flex items-center justify-between font-bold text-neutral-900">
                          <span>
                            Test Cases: {passedCount} / {totalCount} Passed
                            {testResults.status ? ` (${testResults.status})` : ''}
                            {testResults.hidden_evaluated && testResults.hidden_total_tests
                              ? ` • +${testResults.hidden_total_tests} hidden cases evaluated`
                              : ''}
                          </span>
                          <span className="font-mono text-neutral-500">
                            {testResults.execution_time_ms ?? 0} ms
                          </span>
                        </div>
                        {normalizedTestRows.map((tc, idx) => {
                          const isHidden = Boolean(tc.is_hidden) || tc.visibility === 'hidden';
                          const caseNum = tc.case_number ?? idx + 1;
                          return (
                            <div
                              key={caseNum}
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
                                  Test Case {caseNum} {isHidden ? '(Hidden)' : ''} —{' '}
                                  {tc.status || (tc.passed ? 'Passed' : 'Failed')}
                                </span>
                                <span className="font-mono text-[11px]">{tc.execution_time_ms ?? 0} ms</span>
                              </div>
                              {!isHidden && (
                                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 font-mono text-[11px] pt-1">
                                  <div>
                                    <span className="font-bold">Input:</span> {tc.input_data ?? tc.input ?? ''}
                                  </div>
                                  <div>
                                    <span className="font-bold">Expected:</span> {tc.expected_output}
                                  </div>
                                  <div>
                                    <span className="font-bold">Actual:</span> {tc.actual_output ?? ''}
                                  </div>
                                </div>
                              )}
                              {tc.error_message && <div className="font-mono text-rose-700">{tc.error_message}</div>}
                            </div>
                          );
                        })}
                      </>
                    )}
                  </div>
                )}

                {bottomTab === 'submission' && (
                  <div className="space-y-2.5">
                    {!submitResult ? (
                      <p className="text-neutral-500">
                        Click &quot;{submitLabel || 'Submit Solution'}&quot; to evaluate and record your submission.
                      </p>
                    ) : (
                      <>
                        <div
                          className={`rounded-xl border p-3 flex items-center justify-between ${
                            submitResult.submission_status === 'Accepted' ||
                            (submitResult.total_test_cases &&
                              submitResult.passed_test_cases === submitResult.total_test_cases)
                              ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                              : 'bg-rose-50 border-rose-200 text-rose-900'
                          }`}
                        >
                          <div>
                            <div className="text-sm font-bold">
                              {submitResult.submission_status || 'Evaluation Complete'}
                            </div>
                            <div className="text-xs">
                              {submitResult.summary_text ||
                                `${submitResult.passed_test_cases ?? 0} / ${submitResult.total_test_cases ?? 0} Test Cases Passed${
                                  submitResult.attempts_count ? ` • Attempts: ${submitResult.attempts_count}` : ''
                                }`}
                            </div>
                          </div>
                          <span className="font-mono font-bold">{submitResult.execution_time_ms ?? 0} ms</span>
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
