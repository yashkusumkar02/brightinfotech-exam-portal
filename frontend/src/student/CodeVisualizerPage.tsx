import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import Editor from '@monaco-editor/react';
import {
  AlertTriangle,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  Code2,
  Copy,
  Database,
  Eraser,
  Eye,
  GitBranch,
  GraduationCap,
  Layers,
  Pause,
  Play,
  RefreshCw,
  Repeat,
  RotateCcw,
  Terminal,
  Zap,
} from 'lucide-react';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import {
  BeginnerErrorGuideCard,
  BeginnerVariableBoxes,
  CallFrameInfo,
  ErrorGuide,
  LearnConceptVisual,
  TeacherExplanationPanel,
  TeachingStep,
} from './LearnModeVisuals';
import { ScopeFlowCanvas } from './ScopeFlowCanvas';

interface VizTemplate {
  id: string;
  slug: string;
  title: string;
  category: string;
  difficulty: string;
  description: string;
  code_content: string;
  default_stdin: string;
  concepts: string[];
}

interface TraceVar {
  type: string;
  repr: string;
  value: any;
  object_id?: string | null;
  length?: number | null;
}

interface TraceStep {
  step: number;
  line: number;
  event: 'line' | 'call' | 'return' | 'exception';
  function: string;
  active_frame_id?: string;
  source_line: string;
  variables: Record<string, TraceVar>;
  globals?: Record<string, TraceVar>;
  created_vars: string[];
  updated_vars: string[];
  removed_vars: string[];
  changed_vars: string[];
  call_stack: CallFrameInfo[];
  calling?: any;
  returning?: any;
  loop_info?: { line: number; kind: string; iteration: number } | null;
  condition_info?: { expression: string; result: boolean | null; line: number } | null;
  return_value?: any;
  exception?: { type: string; message: string } | null;
  stdout: string;
}

interface TraceResponse {
  session_id: string;
  status: 'completed' | 'error' | 'timeout' | 'syntax_error' | 'blocked';
  error_type?: string | null;
  error_message?: string | null;
  error_line?: number | null;
  execution_time_ms: number;
  concepts: string[];
  source_lines: string[];
  stdout: string;
  total_steps: number;
  steps: TraceStep[];
  total_teaching_steps?: number;
  teaching_steps?: TeachingStep[];
  error_guide?: ErrorGuide | null;
}

const FALLBACK_STARTER_CODE = `def factorial(x):
    if x == 1:
        return 1
    else:
        return x * factorial(x - 1)

num = 4
print("Factorial of", num, "is", factorial(num))
`;

const SPEED_OPTIONS = [
  { label: '0.5x', ms: 1600 },
  { label: '1x', ms: 900 },
  { label: '2x', ms: 450 },
  { label: '4x', ms: 200 },
];

export const CodeVisualizerPage: React.FC = () => {
  const { showToast } = useToast();
  const [searchParams] = useSearchParams();
  const [mode, setMode] = useState<'learn' | 'developer'>('learn');
  const [templates, setTemplates] = useState<VizTemplate[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>('');
  const [programTitle, setProgramTitle] = useState<string>('Python Classroom Lesson');
  const [code, setCode] = useState<string>(FALLBACK_STARTER_CODE);
  const [stdinInput, setStdinInput] = useState<string>('');
  const [showStdin, setShowStdin] = useState(false);

  const [executing, setExecuting] = useState(false);
  const [trace, setTrace] = useState<TraceResponse | null>(null);
  const [stepIdx, setStepIdx] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speedMs, setSpeedMs] = useState<number>(900);
  const [copied, setCopied] = useState(false);

  const editorRef = useRef<any>(null);
  const monacoRef = useRef<any>(null);
  const decorationsRef = useRef<string[]>([]);

  useEffect(() => {
    apiRequest<VizTemplate[]>('/student/visualizer/templates')
      .then((list) => {
        setTemplates(list);
        const paramSlug = searchParams.get('template');
        const matched = paramSlug ? list.find((t) => t.slug === paramSlug) : list[0];
        if (matched) {
          setSelectedTemplateId(matched.id);
          setProgramTitle(matched.title);
          setCode(matched.code_content);
          setStdinInput(matched.default_stdin || '');
          if (matched.default_stdin) setShowStdin(true);
        }
      })
      .catch(() => {
        /* Fallback starter stays usable */
      });
  }, [searchParams]);

  const effectiveTeachingSteps: TeachingStep[] = useMemo(() => {
    if (!trace) return [];
    if (trace.teaching_steps && trace.teaching_steps.length > 0) {
      return trace.teaching_steps;
    }
    return (trace.steps || []).map((st, idx) => ({
      step: idx + 1,
      raw_step: st.step,
      line: st.line,
      event: st.event,
      function: st.function,
      active_frame_id: st.active_frame_id,
      source_line: st.source_line,
      title: `Running Line ${st.line}`,
      concept_badge: 'Python Step',
      what_line_means: `Python executes \`${st.source_line.trim()}\` on line ${st.line}.`,
      what_python_doing: `Running inside ${st.function === '<module>' ? 'Main Block' : `${st.function}()`}.`,
      why_written: 'Python runs instructions one line at a time from top to bottom.',
      what_happens_after: 'Check the variable boxes to inspect updated values.',
      what_happens_next: idx + 1 < trace.steps.length ? 'Python moves to the next statement.' : 'Program finishes.',
      real_world_example: 'Like following steps in order from a recipe.',
      teacher_tip: 'Use Prev Step and Next Step to inspect every state snapshot.',
      visual_model: { kind: 'step_highlight', line: st.line, code: st.source_line },
      variable_changes: Object.entries(st.variables || {}).map(([name, meta]) => ({
        name,
        before: meta.repr,
        after: meta.repr,
        value: meta.value,
        type: meta.type,
        friendly_type: meta.type,
        status: st.created_vars.includes(name)
          ? 'created'
          : st.updated_vars.includes(name)
          ? 'updated'
          : 'unchanged',
      })),
      globals: st.globals || st.variables || {},
      call_stack: st.call_stack || [],
      calling: st.calling || null,
      returning: st.returning || null,
      stdout: st.stdout || '',
      new_stdout: '',
      checkpoint: null,
    }));
  }, [trace]);

  const activeTotalSteps =
    mode === 'learn' ? effectiveTeachingSteps.length : trace?.steps.length || 0;

  const currentLearnStep: TeachingStep | null = useMemo(() => {
    if (!effectiveTeachingSteps.length) return null;
    return effectiveTeachingSteps[Math.min(stepIdx, effectiveTeachingSteps.length - 1)] || null;
  }, [effectiveTeachingSteps, stepIdx]);

  const currentDevStep: TraceStep | null = useMemo(() => {
    if (!trace || !trace.steps.length) return null;
    return trace.steps[Math.min(stepIdx, trace.steps.length - 1)] || null;
  }, [trace, stepIdx]);

  const activeLine =
    mode === 'learn' ? currentLearnStep?.line || 0 : currentDevStep?.line || 0;
  const activeEvent =
    mode === 'learn' ? currentLearnStep?.event || 'line' : currentDevStep?.event || 'line';

  useEffect(() => {
    if (activeTotalSteps > 0 && stepIdx >= activeTotalSteps) {
      setStepIdx(activeTotalSteps - 1);
    }
  }, [mode, activeTotalSteps, stepIdx]);

  useEffect(() => {
    if (!playing || activeTotalSteps === 0) return;
    if (stepIdx >= activeTotalSteps - 1) {
      setPlaying(false);
      return;
    }
    const timer = window.setInterval(() => {
      setStepIdx((prev) => {
        if (prev >= activeTotalSteps - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, speedMs);
    return () => window.clearInterval(timer);
  }, [playing, speedMs, stepIdx, activeTotalSteps]);

  useEffect(() => {
    const editor = editorRef.current;
    const monaco = monacoRef.current;
    if (!editor || !monaco) return;

    const newDecos: any[] = [];
    if (activeLine > 0) {
      newDecos.push({
        range: new monaco.Range(activeLine, 1, activeLine, 1),
        options: {
          isWholeLine: true,
          className:
            activeEvent === 'exception'
              ? 'bg-rose-500/20 border-l-4 border-rose-500'
              : 'bg-orange-500/20 border-l-4 border-orange-500',
        },
      });
      editor.revealLineInCenterIfOutsideViewport?.(activeLine);
    } else if (trace?.error_line && trace.error_line > 0) {
      newDecos.push({
        range: new monaco.Range(trace.error_line, 1, trace.error_line, 1),
        options: {
          isWholeLine: true,
          className: 'bg-rose-500/25 border-l-4 border-rose-500',
        },
      });
    }
    decorationsRef.current = editor.deltaDecorations(decorationsRef.current, newDecos);
  }, [activeLine, activeEvent, trace]);

  const handleSelectTemplate = (tplId: string) => {
    setSelectedTemplateId(tplId);
    const tpl = templates.find((t) => t.id === tplId);
    if (!tpl) return;
    setProgramTitle(tpl.title);
    setCode(tpl.code_content);
    setStdinInput(tpl.default_stdin || '');
    setShowStdin(Boolean(tpl.default_stdin));
    setTrace(null);
    setStepIdx(0);
    setPlaying(false);
  };

  const executeTrace = async (jumpToEnd: boolean) => {
    if (!code.trim()) {
      showToast('Enter Python code before running visualization.', 'error');
      return;
    }
    setExecuting(true);
    setPlaying(false);
    try {
      const res = await apiRequest<TraceResponse>('/student/visualizer/execute', {
        method: 'POST',
        body: JSON.stringify({
          code,
          stdin_input: stdinInput,
          title: programTitle || 'Custom Python Program',
          template_id: selectedTemplateId || null,
        }),
      });
      setTrace(res);
      const count = mode === 'learn' ? (res.teaching_steps?.length || res.total_steps) : res.total_steps;
      setStepIdx(jumpToEnd && count > 0 ? count - 1 : 0);
      if (res.status === 'completed') {
        showToast(
          jumpToEnd
            ? `Program finished in ${res.execution_time_ms} ms.`
            : `Ready! ${count} step(s) traced in ${res.execution_time_ms} ms.`,
          'success',
        );
      } else {
        showToast(res.error_message || `Execution stopped (${res.status}).`, 'error');
      }
    } catch (err: any) {
      showToast(err.message || 'Visualization failed', 'error');
    } finally {
      setExecuting(false);
    }
  };

  const handleFormatCode = () => {
    const formatted = code
      .replace(/\r\n/g, '\n')
      .replace(/\t/g, '    ')
      .split('\n')
      .map((ln) => ln.replace(/\s+$/, ''))
      .join('\n');
    setCode(formatted);
    showToast('Python indentation normalized (4 spaces).', 'success');
  };

  const handleCopyCode = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      showToast('Unable to copy code.', 'error');
    }
  };

  const devDataStructures = useMemo(() => {
    if (!currentDevStep) return [];
    return Object.entries(currentDevStep.variables || {}).filter(([, meta]) =>
      ['str', 'list', 'tuple', 'set', 'dict'].includes(meta.type),
    );
  }, [currentDevStep]);

  const sharedObjectGroups = useMemo(() => {
    if (!currentDevStep) return [];
    const groups: Record<string, string[]> = {};
    Object.entries(currentDevStep.variables || {}).forEach(([name, meta]) => {
      if (meta.object_id) {
        groups[meta.object_id] = [...(groups[meta.object_id] || []), name];
      }
    });
    return Object.entries(groups);
  }, [currentDevStep]);

  const progressPct = useMemo(() => {
    if (!activeTotalSteps) return 0;
    return Math.round(((stepIdx + 1) / activeTotalSteps) * 100);
  }, [stepIdx, activeTotalSteps]);

  const renderDevDataStructureVisual = useCallback((_name: string, meta: TraceVar) => {
    const val = meta.value;
    if ((meta.type === 'list' || meta.type === 'tuple') && Array.isArray(val)) {
      return (
        <div className="flex flex-wrap gap-1.5 mt-1.5">
          {val.map((elem, idx) => (
            <div key={idx} className="rounded-lg border border-neutral-200 bg-neutral-50 px-2 py-1 font-mono text-xs text-center">
              <div className="text-[9px] text-orange-600 font-semibold">[{idx}]</div>
              <div className="text-neutral-900">{JSON.stringify(elem)}</div>
            </div>
          ))}
        </div>
      );
    }
    return <div className="font-mono text-xs text-neutral-600 mt-1">{meta.repr}</div>;
  }, []);

  return (
    <div className="space-y-3">
      {/* Top Toolbar + Programiz-Inspired Step Bar */}
      <div className="rounded-2xl bg-white border border-neutral-200 px-4 py-3 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-orange-600 text-white flex items-center justify-center shrink-0">
              {mode === 'learn' ? <GraduationCap className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
            </div>
            <div>
              <h1 className="text-base sm:text-lg font-bold text-neutral-900 leading-tight">
                DRISHTI Interactive Python Code Visualizer
              </h1>
              <p className="text-[11px] text-neutral-500">
                {mode === 'learn'
                  ? 'Beginner Classroom Mode — step-by-step flow diagrams, variable boxes & teacher guidance.'
                  : 'Developer Mode — execution events, object references & stack frame inspector.'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Learn Mode / Developer Mode Toggle */}
            <div className="inline-flex rounded-xl bg-neutral-100 p-0.5 border border-neutral-200">
              <button
                type="button"
                onClick={() => {
                  setPlaying(false);
                  setMode('learn');
                  setStepIdx(0);
                }}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                  mode === 'learn' ? 'bg-orange-600 text-white shadow-sm' : 'text-neutral-700'
                }`}
              >
                <GraduationCap className="w-3.5 h-3.5" /> Learn Mode
              </button>
              <button
                type="button"
                onClick={() => {
                  setPlaying(false);
                  setMode('developer');
                  setStepIdx(0);
                }}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                  mode === 'developer' ? 'bg-neutral-900 text-white shadow-sm' : 'text-neutral-700'
                }`}
              >
                <Code2 className="w-3.5 h-3.5" /> Developer Mode
              </button>
            </div>

            <select
              aria-label="Example code templates"
              value={selectedTemplateId}
              onChange={(e) => handleSelectTemplate(e.target.value)}
              className="rounded-xl border border-neutral-300 bg-white px-2.5 py-1.5 text-xs font-medium text-neutral-800 max-w-[215px]"
            >
              <option value="">Choose Python Example...</option>
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  [{t.category}] {t.title}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => setShowStdin((s) => !s)}
              className="rounded-xl border border-neutral-300 px-2.5 py-1.5 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
            >
              {showStdin ? 'Hide Stdin' : 'Input (stdin)'}
            </button>

            <button
              type="button"
              disabled={executing}
              onClick={() => executeTrace(true)}
              className="inline-flex items-center gap-1 rounded-xl border border-orange-300 bg-orange-50 hover:bg-orange-100 text-orange-700 px-3 py-1.5 text-xs font-semibold transition"
              title="Execute code and jump to final output"
            >
              <Zap className="w-3.5 h-3.5" /> Run
            </button>

            <button
              type="button"
              disabled={executing}
              onClick={() => executeTrace(false)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 disabled:opacity-60 text-white px-3.5 py-1.5 text-xs font-semibold shadow-sm transition"
            >
              <Play className="w-3.5 h-3.5" /> {executing ? 'Tracing...' : 'Run & Visualize'}
            </button>
          </div>
        </div>

        {/* Sticky Top Step Control Strip (Programiz-style compact controls + progress) */}
        <div className="pt-2.5 border-t border-neutral-100 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={!activeTotalSteps || stepIdx <= 0}
              onClick={() => {
                setPlaying(false);
                setStepIdx((i) => Math.max(0, i - 1));
              }}
              className="inline-flex items-center gap-1 rounded-xl border border-neutral-300 bg-white px-3 py-1.5 text-xs font-semibold hover:bg-neutral-50 disabled:opacity-40"
            >
              <ChevronLeft className="w-4 h-4" /> Prev Step
            </button>

            <div className="inline-flex items-center gap-2 rounded-xl border border-orange-200 bg-orange-50/70 px-2.5 py-1">
              <button
                type="button"
                disabled={!activeTotalSteps}
                onClick={() => {
                  if (stepIdx >= activeTotalSteps - 1) setStepIdx(0);
                  setPlaying((p) => !p);
                }}
                aria-label={playing ? 'Pause' : 'Play'}
                className="inline-flex items-center gap-1 rounded-lg bg-orange-600 hover:bg-orange-700 text-white px-2.5 py-1 text-xs font-semibold disabled:opacity-40"
              >
                {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                {playing ? 'Pause' : 'Play'}
              </button>

              <div className="min-w-[115px]">
                <div className="text-[11px] font-bold text-neutral-800">
                  {activeTotalSteps > 0 ? `Step ${stepIdx + 1} of ${activeTotalSteps}` : 'No active trace'}
                </div>
                <div className="h-1.5 w-full rounded-full bg-neutral-200 overflow-hidden mt-0.5">
                  <div
                    className="h-full bg-orange-600 transition-all duration-200"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
              </div>
            </div>

            <select
              aria-label="Execution speed"
              value={speedMs}
              onChange={(e) => setSpeedMs(Number(e.target.value))}
              className="rounded-xl border border-neutral-300 bg-white px-2 py-1.5 text-xs font-semibold"
            >
              {SPEED_OPTIONS.map((sp) => (
                <option key={sp.ms} value={sp.ms}>
                  {sp.label}
                </option>
              ))}
            </select>

            <button
              type="button"
              disabled={!activeTotalSteps || stepIdx >= activeTotalSteps - 1}
              onClick={() => {
                setPlaying(false);
                setStepIdx((i) => Math.min(activeTotalSteps - 1, i + 1));
              }}
              className="inline-flex items-center gap-1 rounded-xl border border-neutral-300 bg-white px-3 py-1.5 text-xs font-semibold hover:bg-neutral-50 disabled:opacity-40"
            >
              Next Step <ChevronRight className="w-4 h-4" />
            </button>

            <button
              type="button"
              disabled={!activeTotalSteps}
              onClick={() => {
                setPlaying(false);
                setStepIdx(0);
              }}
              className="inline-flex items-center gap-1 rounded-xl border border-neutral-300 bg-white px-2.5 py-1.5 text-xs font-semibold hover:bg-neutral-50 disabled:opacity-40"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Restart
            </button>
          </div>

          {activeTotalSteps > 0 && (
            <div className="flex items-center gap-2 flex-1 max-w-xs min-w-[160px]">
              <input
                type="range"
                aria-label="Execution step scrubber"
                min={0}
                max={Math.max(0, activeTotalSteps - 1)}
                value={stepIdx}
                onChange={(e) => {
                  setPlaying(false);
                  setStepIdx(Number(e.target.value));
                }}
                className="w-full accent-orange-600 cursor-pointer"
              />
              <span className="font-mono text-xs font-bold text-orange-600 shrink-0">{progressPct}%</span>
            </div>
          )}
        </div>
      </div>

      {/* THREE-PANEL WORKSPACE (Side-by-side on lg/desktop, stacked on tablet/mobile) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 items-start">
        {/* LEFT PANEL (4 cols): Code Editor + Output Screen */}
        <div className="lg:col-span-4 space-y-3">
          <div className="rounded-2xl bg-white border border-neutral-200 overflow-hidden shadow-sm">
            <div className="px-3.5 py-2 bg-[#1F2937] text-white flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-mono flex items-center gap-1.5">
                <Code2 className="w-4 h-4 text-orange-400" /> main.py
              </span>
              <div className="flex flex-wrap items-center gap-1">
                <button type="button" onClick={handleFormatCode} className="px-2 py-1 rounded-lg bg-white/10 hover:bg-white/20">
                  Format
                </button>
                <button type="button" onClick={handleCopyCode} className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white/10 hover:bg-white/20">
                  {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                  {copied ? 'Copied' : 'Copy'}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setCode('');
                    setTrace(null);
                    setStepIdx(0);
                    setPlaying(false);
                  }}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white/10 hover:bg-white/20"
                >
                  <Eraser className="w-3 h-3" /> Clear
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setCode(FALLBACK_STARTER_CODE);
                    setTrace(null);
                    setStepIdx(0);
                    setPlaying(false);
                  }}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white/10 hover:bg-white/20"
                >
                  <RotateCcw className="w-3 h-3" /> Reset
                </button>
              </div>
            </div>

            {showStdin && (
              <div className="px-3 py-2 bg-orange-50/70 border-b border-neutral-200">
                <label className="block text-[11px] font-semibold text-neutral-700 mb-1">
                  Input values for `input()` (one per line)
                </label>
                <textarea
                  rows={2}
                  value={stdinInput}
                  onChange={(e) => setStdinInput(e.target.value)}
                  placeholder="Type input values..."
                  className="w-full rounded-xl border border-neutral-300 bg-white font-mono text-xs p-2"
                />
              </div>
            )}

            <Editor
              height="360px"
              defaultLanguage="python"
              theme="vs-dark"
              value={code}
              onChange={(val) => setCode(val ?? '')}
              onMount={(editor, monaco) => {
                editorRef.current = editor;
                monacoRef.current = monaco;
              }}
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

          {/* Output Console */}
          <div className="rounded-2xl bg-[#1F2937] text-white p-3.5 shadow-sm space-y-2">
            <div className="flex items-center justify-between text-xs border-b border-white/10 pb-1.5">
              <span className="flex items-center gap-1.5 font-semibold">
                <Terminal className="w-4 h-4 text-orange-400" /> Output Screen
              </span>
              {trace && (
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                    trace.status === 'completed' ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'
                  }`}
                >
                  {trace.status === 'completed' ? `${trace.execution_time_ms} ms` : trace.status}
                </span>
              )}
            </div>
            <pre className="min-h-[64px] rounded-xl bg-black/40 p-2.5 font-mono text-xs text-emerald-300 whitespace-pre-wrap">
              {mode === 'learn'
                ? currentLearnStep
                  ? currentLearnStep.stdout || '(nothing printed yet at this step)'
                  : trace?.stdout || 'Click "Run & Visualize" to see live output.'
                : currentDevStep
                ? currentDevStep.stdout || '(no output yet)'
                : trace?.stdout || 'Click "Run & Visualize" to execute.'}
            </pre>
          </div>
        </div>

        {/* CENTER PANEL (5 cols): Programiz-Style Scope-Flow Canvas + Visual Classroom */}
        <div className="lg:col-span-5 space-y-3.5">
          {trace?.error_guide && mode === 'learn' && (
            <BeginnerErrorGuideCard guide={trace.error_guide} />
          )}

          {trace?.error_message && mode === 'developer' && (
            <div className="rounded-2xl bg-rose-950 text-rose-100 border border-rose-500/40 p-4 text-xs">
              <div className="font-bold flex items-center gap-1.5 text-rose-300">
                <AlertTriangle className="w-4 h-4" />
                {trace.error_type || 'Execution Error'}
                {trace.error_line ? ` (Line ${trace.error_line})` : ''}
              </div>
              <pre className="whitespace-pre-wrap font-mono text-[11px] mt-1">{trace.error_message}</pre>
            </div>
          )}

          {mode === 'learn' ? (
            currentLearnStep ? (
              <>
                <ScopeFlowCanvas
                  step={currentLearnStep}
                  historySteps={effectiveTeachingSteps}
                  currentIndex={stepIdx}
                  onJumpToStep={(idx) => {
                    setPlaying(false);
                    setStepIdx(idx);
                  }}
                  learnMode
                />

                <LearnConceptVisual step={currentLearnStep} />

                <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h2 className="text-xs font-bold uppercase tracking-wider text-neutral-600">
                      Variable Boxes (Memory Shelves)
                    </h2>
                    <span className="text-[11px] text-neutral-400">
                      {currentLearnStep.variable_changes.length} active
                    </span>
                  </div>
                  <BeginnerVariableBoxes changes={currentLearnStep.variable_changes} />
                </div>
              </>
            ) : !trace?.error_guide ? (
              <div className="rounded-2xl bg-white border border-dashed border-orange-300 p-8 text-center space-y-3">
                <div className="w-12 h-12 rounded-2xl bg-orange-100 text-orange-600 flex items-center justify-center mx-auto">
                  <GraduationCap className="w-6 h-6" />
                </div>
                <h2 className="text-base font-bold text-neutral-900">Ready to Visualize Python Flow</h2>
                <p className="text-sm text-neutral-600">
                  Choose an example (like Recursion, Loops, Functions, or Conditionals) or write your own Python code, then click{' '}
                  <strong className="text-orange-600">Run &amp; Visualize</strong> to see Main Block frames, function call arrows, and variable updates step by step.
                </p>
              </div>
            ) : null
          ) : (
            /* DEVELOPER MODE CENTER */
            <>
              {currentLearnStep && (
                <ScopeFlowCanvas
                  step={currentLearnStep}
                  historySteps={effectiveTeachingSteps}
                  currentIndex={Math.min(stepIdx, Math.max(0, effectiveTeachingSteps.length - 1))}
                  onJumpToStep={(idx) => {
                    setPlaying(false);
                    setStepIdx(idx);
                  }}
                  learnMode={false}
                />
              )}

              <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm space-y-3">
                <div className="text-xs font-bold uppercase tracking-wider text-neutral-500">
                  Variable Inspector ({currentDevStep ? currentDevStep.function : 'Scope'})
                </div>
                {currentDevStep && Object.keys(currentDevStep.variables || {}).length > 0 ? (
                  <div className="overflow-x-auto border border-neutral-200 rounded-xl">
                    <table className="w-full text-xs">
                      <thead className="bg-neutral-50 text-left">
                        <tr>
                          <th className="p-2">Variable</th>
                          <th className="p-2">Type</th>
                          <th className="p-2">Value</th>
                          <th className="p-2">Ref</th>
                          <th className="p-2">State</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-neutral-100">
                        {Object.entries(currentDevStep.variables).map(([varName, meta]) => {
                          const isCreated = currentDevStep.created_vars.includes(varName);
                          const isUpdated = currentDevStep.updated_vars.includes(varName);
                          return (
                            <tr key={varName} className={isCreated || isUpdated ? 'bg-orange-50' : ''}>
                              <td className="p-2 font-mono font-bold">{varName}</td>
                              <td className="p-2 font-mono">{meta.type}</td>
                              <td className="p-2 font-mono break-all">{meta.repr}</td>
                              <td className="p-2 font-mono text-neutral-400">{meta.object_id || '-'}</td>
                              <td className="p-2">{isCreated ? 'NEW' : isUpdated ? 'UPDATED' : 'Active'}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-xs text-neutral-400">No variables in active scope.</p>
                )}
              </div>

              <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm space-y-2.5">
                <div className="text-xs font-bold uppercase tracking-wider text-neutral-500 flex items-center gap-1.5">
                  <Database className="w-3.5 h-3.5 text-orange-600" /> Data Structures &amp; Memory Model
                </div>
                {devDataStructures.length === 0 ? (
                  <p className="text-xs text-neutral-400">No collection objects in active scope.</p>
                ) : (
                  devDataStructures.map(([name, meta]) => (
                    <div key={name} className="rounded-xl border border-neutral-200 p-2.5 text-xs">
                      <div className="flex justify-between font-mono font-bold">
                        <span>{name} ({meta.type})</span>
                        {meta.object_id && <span className="text-orange-600">ref: {meta.object_id}</span>}
                      </div>
                      {renderDevDataStructureVisual(name, meta)}
                    </div>
                  ))
                )}
                {sharedObjectGroups.some(([, vars]) => vars.length > 1) && (
                  <div className="rounded-xl bg-orange-50 border border-orange-200 p-2 text-xs">
                    Shared Object References:{' '}
                    {sharedObjectGroups
                      .filter(([, vars]) => vars.length > 1)
                      .map(([oid, vars]) => `${vars.join(', ')} (${oid})`)
                      .join(' | ')}
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        {/* RIGHT PANEL (3 cols): Beginner Teacher OR Developer Trace Events */}
        <div className="lg:col-span-3 space-y-3.5">
          {mode === 'learn' ? (
            currentLearnStep ? (
              <TeacherExplanationPanel step={currentLearnStep} />
            ) : (
              <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm space-y-3">
                <div className="text-xs font-bold uppercase tracking-wider text-orange-600 flex items-center gap-1.5">
                  <BookOpen className="w-4 h-4" /> Beginner Teacher
                </div>
                <h3 className="font-bold text-neutral-900 text-sm">Classroom Guide</h3>
                <ul className="text-xs text-neutral-600 space-y-2 leading-relaxed">
                  <li>• Every line is explained in plain English.</li>
                  <li>• Function calls and recursion show connected scope blocks with arguments and return arrows.</li>
                  <li>• Variables appear as labelled boxes that highlight when created or updated.</li>
                  <li>• Quick Check questions test your understanding along the way.</li>
                </ul>
              </div>
            )
          ) : (
            <div className="space-y-3">
              <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm space-y-2.5">
                <div className="text-xs font-bold uppercase tracking-wider text-neutral-500 flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5 text-orange-600" /> Function Call Stack
                </div>
                {currentDevStep?.call_stack.length ? (
                  currentDevStep.call_stack.map((frame, i) => (
                    <div key={`${frame.frame_id || frame.function}-${i}`} className="rounded-xl border border-neutral-200 bg-neutral-50 p-2 text-xs font-mono flex justify-between">
                      <span className="truncate">{frame.call_signature || frame.function}</span>
                      <span className="shrink-0">L{frame.line}</span>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-neutral-400">Run trace to view call stack frames.</p>
                )}
              </div>

              <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm space-y-2.5">
                <div className="text-xs font-bold uppercase tracking-wider text-neutral-500 flex items-center gap-1.5">
                  <Repeat className="w-3.5 h-3.5 text-orange-600" /> Telemetry &amp; Events
                </div>
                <div className="text-xs space-y-1">
                  <div>
                    <span className="text-neutral-500">Loop:</span>{' '}
                    {currentDevStep?.loop_info
                      ? `${currentDevStep.loop_info.kind} L${currentDevStep.loop_info.line} (#${currentDevStep.loop_info.iteration})`
                      : 'None'}
                  </div>
                  <div className="flex items-center gap-1">
                    <GitBranch className="w-3 h-3 text-orange-600" />
                    <span className="text-neutral-500">Condition:</span>{' '}
                    {currentDevStep?.condition_info
                      ? `${currentDevStep.condition_info.expression} → ${String(currentDevStep.condition_info.result).toUpperCase()}`
                      : 'None'}
                  </div>
                </div>
              </div>

              <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm space-y-2">
                <div className="text-xs font-bold uppercase tracking-wider text-neutral-500">
                  Execution Event Log
                </div>
                <div className="max-h-72 overflow-y-auto divide-y divide-neutral-100 text-[11px] font-mono">
                  {(trace?.steps || []).map((st, idx) => (
                    <button
                      key={st.step}
                      type="button"
                      onClick={() => {
                        setPlaying(false);
                        setStepIdx(idx);
                      }}
                      className={`w-full text-left px-2 py-1.5 flex items-center justify-between gap-2 hover:bg-orange-50 ${
                        idx === stepIdx ? 'bg-orange-100 font-bold text-orange-900' : 'text-neutral-700'
                      }`}
                    >
                      <span className="truncate">
                        #{st.step} {st.event} L{st.line} ({st.function})
                      </span>
                      <span className="text-neutral-400 shrink-0">{st.source_line.trim().slice(0, 14)}</span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
