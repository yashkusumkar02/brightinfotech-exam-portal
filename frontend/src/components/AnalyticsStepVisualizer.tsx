import React, { useEffect, useRef, useState } from 'react';
import {
  Edit3,
  Eye,
  Lightbulb,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
  Sparkles,
  Terminal,
} from 'lucide-react';

export interface AnalyticsHighlight {
  var: string;
  kind: 'index_1d' | 'slice_1d' | 'index_2d' | 'slice_2d' | 'df_col' | 'df_filter' | 'reshape_source' | 'df_clean';
  indices?: number[];
  start?: number | null;
  stop?: number | null;
  step?: number | null;
  row?: number | null;
  col?: number | null;
  row_start?: number | null;
  row_stop?: number | null;
  col_start?: number | null;
  col_stop?: number | null;
  cols?: string[];
}

export interface AnalyticsTraceStep {
  step_index: number;
  line_number: number;
  code_line: string;
  operation_tag: string;
  changed_vars: string[];
  highlights?: AnalyticsHighlight[];
  stdout: string;
  visual_objects: any[];
  charts?: string[];
  teacher_explanation: string;
}

interface AnalyticsStepVisualizerProps {
  code: string;
  onCodeChange: (nextCode: string) => void;
  lessonDefaultCode?: string;
  lineExplanations?: Array<{ code: string; explanation: string }>;
  vizResult: {
    status?: string;
    stdout?: string;
    stderr?: string;
    friendly_error?: string;
    visual_objects?: any[];
    charts?: string[];
    steps?: AnalyticsTraceStep[];
  } | null;
  runningViz: boolean;
  onRunVisualize: (codeToRun: string) => Promise<void>;
}

const PRESET_SNIPPETS: Array<{ label: string; code: string }> = [
  {
    label: '1D Indexing',
    code: `import numpy as np\narr = np.array([10, 20, 30, 40, 50])\nfirst = arr[0]\nthird = arr[2]\nlast = arr[-1]\nprint(first, third, last)`,
  },
  {
    label: '1D Slicing',
    code: `import numpy as np\narr = np.array([10, 20, 30, 40, 50, 60])\nsub = arr[1:4]\nprint(sub)`,
  },
  {
    label: '2D Grid [r, c]',
    code: `import numpy as np\ngrid = np.array([[10, 20, 30], [40, 50, 60]])\nval = grid[1, 2]\nrow0 = grid[0, :]\nprint(val, row0)`,
  },
  {
    label: 'Reshape 1D→2D',
    code: `import numpy as np\narr = np.arange(1, 7)\ngrid = arr.reshape(2, 3)\nprint(grid)`,
  },
  {
    label: 'Pandas & NaN',
    code: `import pandas as pd\ndf = pd.DataFrame({"name": ["Asha", "Raj", "Meera"], "marks": [88, None, 92]})\nmarks_col = df["marks"]\ndf_clean = df.fillna(75)\nprint(df_clean)`,
  },
];

function normIndex(idx: number, length: number): number {
  return idx < 0 ? length + idx : idx;
}

function get1DHighlightKind(highlights: AnalyticsHighlight[] | undefined, idx: number, length: number): 'index' | 'slice' | null {
  if (!highlights?.length) return null;
  for (const h of highlights) {
    if (h.kind === 'index_1d' && Array.isArray(h.indices)) {
      if (h.indices.some((raw) => normIndex(raw, length) === idx)) return 'index';
    }
    if (h.kind === 'slice_1d') {
      const step = h.step ?? 1;
      if (step <= 0) continue;
      const start = h.start == null ? 0 : Math.max(0, normIndex(h.start, length));
      const stop = h.stop == null ? length : Math.min(length, normIndex(h.stop, length));
      for (let k = start; k < stop; k += step) {
        if (k === idx) return 'slice';
      }
    }
  }
  return null;
}

function get2DCellHighlight(
  highlights: AnalyticsHighlight[] | undefined,
  rIdx: number,
  cIdx: number,
  numRows: number,
  numCols: number,
): 'cell' | 'slice' | null {
  if (!highlights?.length) return null;
  for (const h of highlights) {
    if (h.kind === 'index_2d' && h.row != null && h.col != null) {
      if (normIndex(h.row, numRows) === rIdx && normIndex(h.col, numCols) === cIdx) return 'cell';
    }
    if (h.kind === 'slice_2d') {
      const rMatch =
        h.row != null
          ? normIndex(h.row, numRows) === rIdx
          : rIdx >= (h.row_start == null ? 0 : normIndex(h.row_start, numRows)) &&
            rIdx < (h.row_stop == null ? numRows : normIndex(h.row_stop, numRows));
      const cMatch =
        h.col != null
          ? normIndex(h.col, numCols) === cIdx
          : cIdx >= (h.col_start == null ? 0 : normIndex(h.col_start, numCols)) &&
            cIdx < (h.col_stop == null ? numCols : normIndex(h.col_stop, numCols));
      if (rMatch && cMatch) return 'slice';
    }
  }
  return null;
}

export const AnalyticsStepVisualizer: React.FC<AnalyticsStepVisualizerProps> = ({
  code,
  onCodeChange,
  lessonDefaultCode,
  lineExplanations = [],
  vizResult,
  runningViz,
  onRunVisualize,
}) => {
  const steps = vizResult?.steps || [];
  const [stepIdx, setStepIdx] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeed] = useState<0.7 | 1 | 1.5>(1);
  const [editMode, setEditMode] = useState(false);
  const autoPlayNextRef = useRef(false);
  const normalizedCode = code.trim();

  // Sync when new execution trace arrives
  useEffect(() => {
    setStepIdx(0);
    if (autoPlayNextRef.current && (vizResult?.steps?.length || 0) > 1) {
      setIsPlaying(true);
    } else {
      setIsPlaying(false);
    }
    autoPlayNextRef.current = false;
  }, [vizResult]);

  // Auto-play timer advancing step-by-step until final step
  useEffect(() => {
    if (!isPlaying || steps.length <= 1) return;
    if (stepIdx >= steps.length - 1) {
      setIsPlaying(false);
      return;
    }
    const delayMs = Math.round(1150 / speed);
    const timer = window.setTimeout(() => {
      setStepIdx((prev) => Math.min(steps.length - 1, prev + 1));
    }, delayMs);
    return () => window.clearTimeout(timer);
  }, [isPlaying, stepIdx, steps.length, speed]);

  const activeStep: AnalyticsTraceStep | null = steps.length > 0 ? steps[Math.min(stepIdx, steps.length - 1)] : null;
  const activeVisuals = activeStep ? activeStep.visual_objects : vizResult?.visual_objects || [];
  const activeStdout = activeStep ? activeStep.stdout : vizResult?.stdout || '';
  const activeCharts =
    activeStep && activeStep.charts && activeStep.charts.length > 0
      ? activeStep.charts
      : stepIdx >= steps.length - 1
      ? vizResult?.charts || []
      : [];

  const handleVisualizeClick = async (targetCode: string) => {
    if (!targetCode.trim()) return;
    autoPlayNextRef.current = true;
    setEditMode(false);
    await onRunVisualize(targetCode);
  };

  const handleLoadPreset = async (presetCode: string) => {
    onCodeChange(presetCode);
    await handleVisualizeClick(presetCode);
  };

  const codeLines = code.replace(/\r\n/g, '\n').split('\n');
  const progressPct = steps.length > 0 ? Math.round(((stepIdx + 1) / steps.length) * 100) : 0;

  const renderVisualObject = (obj: any, idx: number) => {
    const isChanged = Boolean(obj.changed);
    const highlights: AnalyticsHighlight[] | undefined = obj.highlights;

    if (obj.kind === 'scalar') {
      return (
        <div
          key={`${obj.name}-${idx}`}
          className={`inline-flex items-center gap-2 rounded-xl border px-3 py-2 text-xs transition-all duration-300 ${
            isChanged
              ? 'border-orange-500 bg-orange-50 ring-2 ring-orange-200 shadow-sm'
              : 'border-neutral-200 bg-white'
          }`}
        >
          <span className="font-mono font-bold text-neutral-900">{obj.name}</span>
          <span className="text-neutral-400">=</span>
          <span className="font-mono font-bold text-orange-700">{obj.value}</span>
          <span className="rounded bg-neutral-100 px-1.5 py-0.5 text-[10px] font-mono text-neutral-500">{obj.type}</span>
          {isChanged && (
            <span className="rounded-full bg-orange-600 px-1.5 py-0.5 text-[9px] font-bold uppercase text-white">
              Updated
            </span>
          )}
        </div>
      );
    }

    if (obj.kind === 'ndarray' || obj.kind === 'list_1d' || obj.kind === 'list_2d') {
      const isNdarray = obj.kind === 'ndarray';
      const is2D = isNdarray
        ? obj.ndim === 2 && Array.isArray(obj.data) && Array.isArray(obj.data[0])
        : obj.kind === 'list_2d' && Array.isArray(obj.data) && Array.isArray(obj.data[0]);
      const is1D = isNdarray ? obj.ndim === 1 && Array.isArray(obj.data) : obj.kind === 'list_1d' && Array.isArray(obj.data);
      const hasReshapeBadge = isChanged && activeStep?.operation_tag === 'reshape' && is2D;

      return (
        <div
          key={`${obj.name}-${idx}`}
          className={`rounded-xl border p-3.5 space-y-2.5 transition-all duration-300 ${
            isChanged
              ? 'border-orange-500 bg-orange-50/40 ring-2 ring-orange-200 shadow-sm'
              : highlights?.length
              ? 'border-emerald-400 bg-emerald-50/30 ring-2 ring-emerald-200'
              : 'border-neutral-200 bg-white'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-mono font-bold text-neutral-900">
                {obj.name}{' '}
                <span className={isNdarray ? 'text-orange-600' : 'text-sky-600'}>
                  ({isNdarray ? 'NumPy ndarray' : 'Python list'})
                </span>
              </span>
              {isChanged && (
                <span className="rounded-full bg-orange-600 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                  {hasReshapeBadge ? 'Reshaped 1D→2D' : 'Updated'}
                </span>
              )}
              {highlights?.some((h) => h.kind === 'index_1d' || h.kind === 'index_2d') && (
                <span className="rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                  Indexed Element
                </span>
              )}
              {highlights?.some((h) => h.kind === 'slice_1d' || h.kind === 'slice_2d') && (
                <span className="rounded-full bg-sky-600 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                  Sliced Range
                </span>
              )}
            </div>
            <span className="text-[11px] font-mono text-neutral-500">
              {isNdarray
                ? `shape=${JSON.stringify(obj.shape)} • ndim=${obj.ndim} • dtype=${obj.dtype}`
                : `len=${obj.length}`}
            </span>
          </div>

          {hasReshapeBadge && (
            <div className="rounded-lg border border-orange-200 bg-orange-50 px-3 py-1.5 text-[11px] text-orange-900 font-medium">
              Arranged {obj.size} elements cleanly into {obj.shape[0]} rows × {obj.shape[1]} columns.
            </div>
          )}

          {is1D && (
            <div className="flex flex-wrap gap-2">
              {obj.data.map((val: any, cIdx: number) => {
                const hlKind = get1DHighlightKind(highlights, cIdx, obj.data.length);
                return (
                  <div
                    key={cIdx}
                    className={`rounded-lg border px-3 py-1.5 text-center min-w-[48px] transition-all duration-300 ${
                      hlKind === 'index'
                        ? 'border-emerald-500 bg-emerald-100 ring-2 ring-emerald-300 scale-105'
                        : hlKind === 'slice'
                        ? 'border-sky-500 bg-sky-100 ring-2 ring-sky-200 scale-105'
                        : isChanged
                        ? 'border-orange-300 bg-orange-50'
                        : 'border-neutral-200 bg-neutral-50'
                    }`}
                  >
                    <div
                      className={`text-[10px] font-mono font-bold ${
                        hlKind === 'index' ? 'text-emerald-700' : hlKind === 'slice' ? 'text-sky-700' : 'text-orange-600'
                      }`}
                    >
                      [{cIdx}]
                    </div>
                    <div className="text-sm font-mono font-bold text-neutral-900">{String(val)}</div>
                  </div>
                );
              })}
            </div>
          )}

          {is2D && (
            <div className="overflow-x-auto">
              <table className="border-collapse text-xs font-mono">
                <thead>
                  <tr>
                    <th className="px-2 py-1 text-neutral-400 text-[10px]">r\c</th>
                    {(obj.data[0] || []).map((_: any, cIdx: number) => (
                      <th key={cIdx} className="px-3 py-1 text-orange-600 text-[10px]">
                        col {cIdx}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {obj.data.map((row: any[], rIdx: number) => (
                    <tr key={rIdx}>
                      <td className="px-2 py-1 text-orange-600 text-[10px] font-bold">row {rIdx}</td>
                      {row.map((cell: any, cIdx: number) => {
                        const cellHl = get2DCellHighlight(highlights, rIdx, cIdx, obj.data.length, row.length);
                        return (
                          <td
                            key={cIdx}
                            className={`border px-3 py-1.5 text-center font-bold transition-all duration-300 ${
                              cellHl === 'cell'
                                ? 'border-emerald-600 bg-emerald-200 text-emerald-950 ring-2 ring-emerald-300'
                                : cellHl === 'slice'
                                ? 'border-sky-500 bg-sky-100 text-sky-950'
                                : isChanged
                                ? 'border-orange-200 bg-orange-50/70 text-neutral-900'
                                : 'border-neutral-200 bg-neutral-50 text-neutral-900'
                            }`}
                          >
                            {String(cell)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    if (obj.kind === 'dataframe') {
      const highlightedCols = new Set(
        (highlights || []).filter((h) => h.kind === 'df_col').flatMap((h) => h.cols || []),
      );
      const isCleanStep = isChanged && activeStep?.operation_tag === 'df_clean';

      return (
        <div
          key={`${obj.name}-${idx}`}
          className={`rounded-xl border p-3.5 space-y-2 transition-all duration-300 ${
            isChanged
              ? 'border-indigo-500 bg-indigo-50/30 ring-2 ring-indigo-200 shadow-sm'
              : 'border-indigo-200 bg-white'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-mono font-bold text-neutral-900">
                {obj.name} <span className="text-indigo-600">(Pandas DataFrame)</span>
              </span>
              {isChanged && (
                <span className="rounded-full bg-indigo-600 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                  {isCleanStep ? 'Cleaned Table' : 'Updated'}
                </span>
              )}
            </div>
            <span className="text-[11px] font-mono text-neutral-500">
              {obj.shape[0]} rows × {obj.shape[1]} columns
            </span>
          </div>
          <div className="overflow-x-auto border border-neutral-200 rounded-lg bg-white">
            <table className="w-full text-xs">
              <thead className="bg-neutral-50">
                <tr>
                  <th className="px-2.5 py-1.5 text-left text-neutral-400 font-mono">idx</th>
                  {(obj.columns || []).map((col: string) => {
                    const colMissing = obj.missing_counts?.[col] || 0;
                    const isColHl = highlightedCols.has(col);
                    return (
                      <th
                        key={col}
                        className={`px-2.5 py-1.5 text-left font-bold ${
                          isColHl ? 'bg-amber-100 text-amber-950' : 'text-neutral-800'
                        }`}
                      >
                        <div className="flex items-center gap-1.5">
                          <span>{col}</span>
                          {colMissing > 0 && (
                            <span className="rounded bg-rose-100 px-1 text-[9px] font-bold text-rose-700">
                              {colMissing} NaN
                            </span>
                          )}
                        </div>
                        <span className="block text-[10px] font-normal text-neutral-400">{obj.dtypes?.[col]}</span>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100">
                {(obj.rows || []).map((r: any, rIdx: number) => (
                  <tr key={rIdx}>
                    <td className="px-2.5 py-1.5 font-mono text-orange-600 font-bold">{r.index}</td>
                    {(r.values || []).map((val: any, cIdx: number) => {
                      const colName = obj.columns?.[cIdx];
                      const isColHl = highlightedCols.has(colName);
                      return (
                        <td
                          key={cIdx}
                          className={`px-2.5 py-1.5 font-mono ${
                            val === null
                              ? 'bg-rose-50 text-rose-600 font-bold italic'
                              : isColHl
                              ? 'bg-amber-50/70 text-amber-950 font-semibold'
                              : 'text-neutral-800'
                          }`}
                        >
                          {val === null ? 'NaN' : val}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      );
    }

    if (obj.kind === 'series') {
      return (
        <div
          key={`${obj.name}-${idx}`}
          className={`rounded-xl border p-3.5 space-y-2 transition-all duration-300 ${
            isChanged ? 'border-indigo-500 bg-indigo-50/40 ring-2 ring-indigo-200' : 'border-indigo-200 bg-white'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-mono font-bold text-neutral-900">
              {obj.name} <span className="text-indigo-600">(Pandas Series)</span>
            </span>
            <span className="text-[11px] font-mono text-neutral-500">
              len={obj.length} • dtype={obj.dtype}
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {(obj.items || []).map((item: any, itemIdx: number) => (
              <div key={itemIdx} className="rounded-lg border border-indigo-200 bg-indigo-50/50 px-2.5 py-1.5 text-center">
                <div className="text-[10px] font-mono text-indigo-600">idx {item.index}</div>
                <div className={`text-xs font-mono font-bold ${item.value === null ? 'text-rose-600 italic' : 'text-neutral-900'}`}>
                  {item.value === null ? 'NaN' : item.value}
                </div>
              </div>
            ))}
          </div>
        </div>
      );
    }

    return null;
  };

  return (
    <div className="rounded-2xl border border-neutral-200 bg-white p-6 shadow-sm space-y-4">
      {/* Header + Primary Run Step Trace CTA */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-orange-600">
            <Eye className="w-4 h-4" /> Section B — Live Step-by-Step Code &amp; Data Visualizer
          </div>
          <p className="text-xs text-neutral-500 mt-0.5">
            Step through Python execution line by line to watch variables, NumPy shapes, array slices, and DataFrames build in real time.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setEditMode((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-colors ${
              editMode
                ? 'border-orange-500 bg-orange-50 text-orange-700'
                : 'border-neutral-200 bg-white hover:bg-neutral-50 text-neutral-700'
            }`}
          >
            <Edit3 className="w-3.5 h-3.5" /> {editMode ? 'View Line Tracer' : 'Edit Code'}
          </button>
          <button
            type="button"
            disabled={runningViz}
            onClick={() => handleVisualizeClick(code)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-1.5 text-xs font-semibold shadow-sm"
          >
            <Sparkles className="w-3.5 h-3.5" /> {runningViz ? 'Tracing Execution...' : 'Visualize Step-by-Step'}
          </button>
        </div>
      </div>

      {/* Interactive Preset Bar */}
      <div className="flex flex-wrap items-center gap-1.5 border-b border-neutral-100 pb-3">
        <span className="text-[11px] font-bold text-neutral-500 mr-1">Try Visual Demo:</span>
        {lessonDefaultCode && (
          <button
            type="button"
            onClick={() => handleLoadPreset(lessonDefaultCode)}
            className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition-colors ${
              normalizedCode === lessonDefaultCode.trim()
                ? 'border-orange-300 bg-orange-50 text-orange-800'
                : 'border-neutral-200 bg-neutral-50 hover:bg-orange-50 hover:border-orange-200 text-neutral-700 hover:text-orange-800'
            }`}
          >
            Lesson Example
          </button>
        )}
        {PRESET_SNIPPETS.map((p) => {
          const isActivePreset = normalizedCode === p.code.trim();
          return (
            <button
              key={p.label}
              type="button"
              onClick={() => handleLoadPreset(p.code)}
              className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                isActivePreset
                  ? 'border-orange-300 bg-orange-50 text-orange-800'
                  : 'border-neutral-200 bg-neutral-50 hover:bg-orange-50 hover:border-orange-200 text-neutral-700 hover:text-orange-800'
              }`}
            >
              {p.label}
            </button>
          );
        })}
      </div>

      {/* Step Playback Control Bar */}
      {steps.length > 0 && (
        <div className="rounded-xl border border-neutral-200 bg-neutral-900 text-white px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                setIsPlaying(false);
                setStepIdx(0);
              }}
              disabled={stepIdx === 0}
              className="inline-flex items-center gap-1 rounded-lg bg-neutral-800 hover:bg-neutral-700 disabled:opacity-40 px-2.5 py-1.5 text-xs font-semibold"
              title="Restart from Step 1"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Restart
            </button>
            <button
              type="button"
              onClick={() => {
                setIsPlaying(false);
                setStepIdx((i) => Math.max(0, i - 1));
              }}
              disabled={stepIdx === 0}
              className="inline-flex items-center gap-1 rounded-lg bg-neutral-800 hover:bg-neutral-700 disabled:opacity-40 px-2.5 py-1.5 text-xs font-semibold"
            >
              <SkipBack className="w-3.5 h-3.5" /> Prev Step
            </button>
            <button
              type="button"
              onClick={() => {
                if (!isPlaying && stepIdx >= steps.length - 1) setStepIdx(0);
                setIsPlaying((p) => !p);
              }}
              className="inline-flex items-center gap-1 rounded-lg bg-orange-600 hover:bg-orange-500 px-3 py-1.5 text-xs font-bold"
            >
              {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              {isPlaying ? 'Pause' : 'Play'}
            </button>
            <button
              type="button"
              onClick={() => {
                setIsPlaying(false);
                setStepIdx((i) => Math.min(steps.length - 1, i + 1));
              }}
              disabled={stepIdx >= steps.length - 1}
              className="inline-flex items-center gap-1 rounded-lg bg-neutral-800 hover:bg-neutral-700 disabled:opacity-40 px-2.5 py-1.5 text-xs font-semibold"
            >
              Next Step <SkipForward className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="flex items-center gap-3 flex-1 min-w-[200px] max-w-md">
            <span className="text-xs font-mono font-bold text-orange-300 whitespace-nowrap">
              Step {stepIdx + 1} of {steps.length}
            </span>
            <div className="flex-1 h-2 rounded-full bg-neutral-800 overflow-hidden">
              <div
                className="h-full bg-orange-500 transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
            <div className="inline-flex rounded-lg bg-neutral-800 p-0.5 text-[11px] font-mono">
              {([0.7, 1, 1.5] as const).map((spd) => (
                <button
                  key={spd}
                  type="button"
                  onClick={() => setSpeed(spd)}
                  className={`px-2 py-0.5 rounded-md ${
                    speed === spd ? 'bg-orange-600 text-white font-bold' : 'text-neutral-300 hover:text-white'
                  }`}
                >
                  {spd}x
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 3-Panel Interactive Execution Workspace */}
      <div className="grid xl:grid-cols-12 gap-4">
        {/* LEFT PANEL: Line-Highlighted Tracer or Code Editor */}
        <div className="xl:col-span-4 space-y-3">
          {editMode || steps.length === 0 ? (
            <div className="space-y-2">
              <div className="flex items-center justify-between text-[11px] font-bold text-neutral-600">
                <span>Python / NumPy / Pandas Editor</span>
                <span>Edit and click Visualize Step-by-Step</span>
              </div>
              <textarea
                rows={9}
                value={code}
                onChange={(e) => onCodeChange(e.target.value)}
                className="w-full rounded-xl bg-neutral-900 text-emerald-300 font-mono text-xs p-4 outline-none border border-neutral-800 focus:border-orange-500"
              />
            </div>
          ) : (
            <div className="rounded-xl bg-neutral-950 border border-neutral-800 overflow-hidden">
              <div className="flex items-center justify-between px-3.5 py-2 border-b border-neutral-800 bg-neutral-900 text-[11px]">
                <span className="font-bold text-neutral-300">Live Executing Code</span>
                {activeStep && (
                  <span className="font-mono font-bold text-emerald-400">
                    ▶ Executing Line {activeStep.line_number}
                  </span>
                )}
              </div>
              <div className="py-2 font-mono text-xs overflow-x-auto">
                {codeLines.map((lineText, i) => {
                  const lineNum = i + 1;
                  const isActive = activeStep?.line_number === lineNum;
                  return (
                    <div
                      key={lineNum}
                      className={`flex items-center gap-2 px-3 py-1 transition-colors ${
                        isActive
                          ? 'bg-emerald-500/20 border-l-4 border-emerald-400 text-white'
                          : 'border-l-4 border-transparent text-neutral-400'
                      }`}
                    >
                      <span className="w-5 text-right text-[11px] text-neutral-500 select-none">{lineNum}</span>
                      <span className="w-3 text-[11px] font-bold text-emerald-400 select-none">
                        {isActive ? '▶' : ''}
                      </span>
                      <span className={`whitespace-pre ${isActive ? 'text-emerald-200 font-semibold' : 'text-neutral-300'}`}>
                        {lineText || ' '}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Optional Step Timeline Quick Jump */}
          {steps.length > 1 && (
            <div className="flex flex-wrap items-center gap-1">
              {steps.map((s, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => {
                    setIsPlaying(false);
                    setStepIdx(idx);
                  }}
                  className={`px-2 py-0.5 rounded-md text-[10px] font-mono font-bold border transition-colors ${
                    idx === stepIdx
                      ? 'border-orange-500 bg-orange-600 text-white'
                      : idx < stepIdx
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : 'border-neutral-200 bg-white text-neutral-500 hover:bg-neutral-50'
                  }`}
                >
                  S{s.step_index}·L{s.line_number}
                </button>
              ))}
            </div>
          )}

          {lineExplanations.length > 0 && (
            <div className="space-y-1.5 text-xs pt-1">
              <div className="font-bold text-neutral-700">Key Concept Notes:</div>
              {lineExplanations.map((le, idx) => (
                <div key={idx} className="rounded-lg border border-neutral-200 bg-neutral-50 px-3 py-2">
                  <span className="font-mono font-bold text-orange-700">{le.code}</span>
                  <span className="text-neutral-600 ml-2">— {le.explanation}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* CENTER PANEL: Live Memory & Array/DataFrame State */}
        <div className="xl:col-span-5 rounded-xl border border-neutral-200 bg-neutral-50/70 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-neutral-800">
              Live Data &amp; Memory Structure {activeStep ? `(After Line ${activeStep.line_number})` : ''}
            </span>
            {activeStep?.changed_vars?.length ? (
              <span className="rounded-full bg-orange-100 text-orange-800 px-2 py-0.5 text-[10px] font-bold">
                Updated: {activeStep.changed_vars.join(', ')}
              </span>
            ) : null}
          </div>

          {vizResult?.friendly_error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              <div className="font-bold mb-1">Beginner Error Help:</div>
              {vizResult.friendly_error}
            </div>
          )}

          {activeVisuals.length === 0 && !vizResult?.friendly_error ? (
            <div className="rounded-xl border border-dashed border-neutral-300 bg-white p-6 text-center text-xs text-neutral-500">
              No arrays, tables, or variables stored in memory yet at this line. Click <strong>Next Step</strong> or{' '}
              <strong>Play</strong> to watch variables appear!
            </div>
          ) : (
            <div className="space-y-2.5">
              {activeVisuals.filter((v: any) => v.kind === 'scalar').length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {activeVisuals
                    .filter((v: any) => v.kind === 'scalar')
                    .map((obj: any, i: number) => renderVisualObject(obj, i))}
                </div>
              )}
              {activeVisuals
                .filter((v: any) => v.kind !== 'scalar')
                .map((obj: any, i: number) => renderVisualObject(obj, i))}
            </div>
          )}
        </div>

        {/* RIGHT PANEL: Beginner Teacher Step Explanation + Live Console & Chart */}
        <div className="xl:col-span-3 space-y-3">
          <div className="rounded-xl border border-orange-200 bg-orange-50/70 p-4 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold text-orange-900">
                <Lightbulb className="w-4 h-4 text-orange-600" />
                Teacher Explanation
              </span>
              {activeStep && (
                <span className="rounded bg-white px-2 py-0.5 text-[10px] font-mono font-bold text-orange-700 border border-orange-200">
                  Line {activeStep.line_number}
                </span>
              )}
            </div>
            <p className="text-xs text-neutral-800 leading-relaxed">
              {activeStep?.teacher_explanation ||
                'Click Visualize Step-by-Step to trace each line with live beginner explanations.'}
            </p>
          </div>

          <div className="rounded-xl border border-neutral-200 bg-neutral-900 text-white p-3.5 space-y-1.5">
            <div className="flex items-center gap-1.5 text-[11px] font-bold text-neutral-400">
              <Terminal className="w-3.5 h-3.5 text-emerald-400" /> Live Console Output
            </div>
            <pre className="font-mono text-xs text-emerald-300 whitespace-pre-wrap min-h-[48px] max-h-48 overflow-y-auto">
              {activeStdout ? activeStdout : '(no output printed yet at this step)'}
            </pre>
          </div>

          {activeCharts.map((src: string, i: number) => (
            <div key={i} className="rounded-xl border border-neutral-200 bg-white p-2">
              <div className="text-[11px] font-bold text-neutral-600 mb-1.5">Rendered Matplotlib Chart</div>
              <img src={src} alt="Visual Output Chart" className="w-full max-h-56 object-contain rounded-lg" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
