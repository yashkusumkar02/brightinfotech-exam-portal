import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  BookOpen,
  Box,
  Calculator,
  CheckCircle2,
  Cpu,
  GitBranch,
  HelpCircle,
  Keyboard,
  Lightbulb,
  Monitor,
  Repeat,
  RotateCw,
  Sparkles,
  XCircle,
} from 'lucide-react';

export interface TeachingVariableChange {
  name: string;
  before?: string | null;
  after?: string | null;
  value?: any;
  type?: string;
  friendly_type: string;
  status: 'created' | 'updated' | 'unchanged';
}

export interface TeachingCheckpoint {
  id: string;
  question: string;
  options: string[];
  correct_index: number;
  explanation: string;
}

export interface CallFrameInfo {
  frame_id?: string;
  caller_frame_id?: string | null;
  caller_line?: number | null;
  function: string;
  call_signature?: string;
  call_args?: { name: string; repr: string }[];
  line: number;
  variables: Record<string, { type: string; repr: string; value: any; object_id?: string | null; length?: number | null }>;
}

export interface TeachingStep {
  step: number;
  raw_step: number;
  line: number;
  event: string;
  function: string;
  active_frame_id?: string;
  source_line: string;
  title: string;
  concept_badge: string;
  what_line_means: string;
  what_python_doing: string;
  why_written: string;
  what_happens_after: string;
  what_happens_next: string;
  real_world_example: string;
  teacher_tip: string;
  visual_model: Record<string, any>;
  variable_changes: TeachingVariableChange[];
  globals?: Record<string, { type: string; repr: string; value: any; object_id?: string | null; length?: number | null }>;
  call_stack?: CallFrameInfo[];
  calling?: {
    from_frame_id: string;
    from_function: string;
    to_frame_id: string;
    to_signature: string;
    call_args: { name: string; repr: string }[];
    caller_line?: number | null;
  } | null;
  returning?: {
    from_frame_id: string;
    from_signature: string;
    to_frame_id: string;
    return_value: any;
    return_repr: string;
  } | null;
  stdout: string;
  new_stdout: string;
  checkpoint?: TeachingCheckpoint | null;
}

export interface ErrorGuide {
  error_type: string;
  friendly_title: string;
  error_line?: number | null;
  bad_line?: string;
  what_went_wrong: string;
  why_python_reported: string;
  how_to_fix: string;
  corrected_example?: string;
}

const friendlyTypeBadgeColor = (pyType?: string) => {
  switch (pyType) {
    case 'int':
    case 'float':
      return 'bg-blue-50 text-blue-700 border-blue-200';
    case 'str':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    case 'bool':
      return 'bg-purple-50 text-purple-700 border-purple-200';
    case 'list':
    case 'tuple':
    case 'set':
    case 'dict':
      return 'bg-orange-50 text-orange-700 border-orange-200';
    default:
      return 'bg-neutral-100 text-neutral-700 border-neutral-200';
  }
};

export const BeginnerErrorGuideCard: React.FC<{ guide: ErrorGuide }> = ({ guide }) => (
  <div className="rounded-2xl border-2 border-rose-200 bg-rose-50/70 p-5 space-y-4 shadow-sm">
    <div className="flex items-start gap-3">
      <div className="w-10 h-10 rounded-xl bg-rose-600 text-white flex items-center justify-center shrink-0">
        <AlertTriangle className="w-5 h-5" />
      </div>
      <div>
        <span className="inline-block px-2.5 py-0.5 rounded-full bg-rose-100 text-rose-700 text-[11px] font-bold uppercase">
          {guide.error_type}{guide.error_line ? ` • Line ${guide.error_line}` : ''}
        </span>
        <h3 className="text-base font-bold text-neutral-900 mt-1">{guide.friendly_title}</h3>
      </div>
    </div>

    {guide.bad_line && (
      <div className="rounded-xl bg-white border border-rose-200 px-3.5 py-2 font-mono text-xs text-rose-800">
        Line {guide.error_line}: <strong>{guide.bad_line}</strong>
      </div>
    )}

    <div className="space-y-2.5 text-sm text-neutral-800">
      <div>
        <div className="text-xs font-bold uppercase text-rose-700">What went wrong?</div>
        <p className="mt-0.5">{guide.what_went_wrong}</p>
      </div>
      <div>
        <div className="text-xs font-bold uppercase text-neutral-600">Why did Python stop here?</div>
        <p className="mt-0.5 text-neutral-700">{guide.why_python_reported}</p>
      </div>
      <div className="rounded-xl bg-white border border-emerald-200 p-3">
        <div className="text-xs font-bold uppercase text-emerald-700">How to fix it</div>
        <p className="mt-0.5 text-neutral-800">{guide.how_to_fix}</p>
      </div>
      {guide.corrected_example && (
        <div>
          <div className="text-xs font-bold uppercase text-neutral-600 mb-1">Example of working code</div>
          <pre className="rounded-xl bg-neutral-900 text-emerald-300 p-3 text-xs font-mono overflow-x-auto">
            {guide.corrected_example}
          </pre>
        </div>
      )}
    </div>
  </div>
);

export const LearnConceptVisual: React.FC<{ step: TeachingStep }> = ({ step }) => {
  const vm = step.visual_model || {};
  const kind = vm.kind || 'step_highlight';

  if (kind === 'arithmetic') {
    return (
      <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-orange-700">
            <Calculator className="w-4 h-4" /> {vm.operator_name || 'Math Calculation'}
          </span>
          <span className="text-xs font-semibold text-neutral-500">Right → Left Assignment</span>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-2 py-2">
          <div className="rounded-xl bg-white border border-neutral-200 px-3.5 py-2 text-center shadow-sm">
            <div className="text-[10px] text-neutral-500 font-mono">{vm.left_label}</div>
            <div className="text-base font-bold text-neutral-900 font-mono">{vm.left_value}</div>
          </div>
          <span className="w-8 h-8 rounded-full bg-orange-600 text-white font-bold flex items-center justify-center text-sm shadow-sm">
            {vm.operator}
          </span>
          <div className="rounded-xl bg-white border border-neutral-200 px-3.5 py-2 text-center shadow-sm">
            <div className="text-[10px] text-neutral-500 font-mono">{vm.right_label}</div>
            <div className="text-base font-bold text-neutral-900 font-mono">{vm.right_value}</div>
          </div>
          <ArrowRight className="w-4 h-4 text-orange-600" />
          <div className="rounded-xl bg-emerald-600 text-white px-4 py-2 text-center shadow-sm">
            <div className="text-[10px] text-emerald-100 font-semibold">Stored in {vm.target}</div>
            <div className="text-base font-bold font-mono">{vm.result_value}</div>
          </div>
        </div>
      </div>
    );
  }

  if (kind === 'conditional') {
    const isTrue = vm.result === true;
    return (
      <div className="rounded-2xl border border-orange-200 bg-orange-50/40 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-orange-700">
            <GitBranch className="w-4 h-4" /> Decision Flowchart ({vm.keyword || 'if'})
          </span>
          <span
            className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
              isTrue ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-800'
            }`}
          >
            {isTrue ? 'YES (TRUE)' : 'NO (FALSE)'}
          </span>
        </div>

        <div className="flex flex-col items-center gap-2 py-1 text-center">
          <div className="rounded-xl bg-white border-2 border-orange-400 px-4 py-2.5 shadow-sm max-w-full">
            <div className="text-[11px] font-semibold text-neutral-500">Check Question</div>
            <div className="font-mono text-sm font-bold text-neutral-900">{vm.expression}</div>
            <div className="font-mono text-xs text-orange-700 mt-0.5">→ {vm.evaluated_expression}</div>
          </div>

          <div className="grid grid-cols-2 gap-3 w-full pt-1">
            <div
              className={`rounded-xl border p-3 transition ${
                isTrue
                  ? 'border-emerald-500 bg-emerald-50 shadow-sm ring-2 ring-emerald-200'
                  : 'border-neutral-200 bg-white opacity-50'
              }`}
            >
              <div className="text-xs font-bold text-emerald-700 flex items-center justify-center gap-1">
                <CheckCircle2 className="w-3.5 h-3.5" /> YES (TRUE)
              </div>
              <div className="text-[11px] text-neutral-700 mt-1">
                Run indented `{vm.keyword}` block
              </div>
            </div>

            <div
              className={`rounded-xl border p-3 transition ${
                !isTrue
                  ? 'border-orange-500 bg-orange-50 shadow-sm ring-2 ring-orange-200'
                  : 'border-neutral-200 bg-white opacity-50'
              }`}
            >
              <div className="text-xs font-bold text-orange-700 flex items-center justify-center gap-1">
                <XCircle className="w-3.5 h-3.5" /> NO (FALSE)
              </div>
              <div className="text-[11px] text-neutral-700 mt-1">
                {vm.has_else ? 'Skip & move to elif / else' : 'Skip indented block'}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (kind === 'for_loop') {
    const seq: string[] = Array.isArray(vm.sequence_values) ? vm.sequence_values : [];
    const activeIdx = vm.completed ? -1 : Math.max(0, (vm.iteration || 1) - 1);
    return (
      <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-orange-700">
            <Repeat className="w-4 h-4" />
            {vm.is_nested ? 'Nested For Loop' : 'For Loop Step-by-Step'}
          </span>
          <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-orange-600 text-white">
            {vm.completed ? 'Completed!' : `Iteration #${vm.iteration}`}
          </span>
        </div>

        {vm.is_nested && vm.outer_var && (
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="rounded-xl bg-white border border-neutral-200 p-2.5">
              <span className="text-[10px] font-bold uppercase text-neutral-500">Outer Loop</span>
              <div className="font-mono font-bold text-neutral-900 mt-0.5">
                {vm.outer_var} = {vm.outer_value ?? '?'}
              </div>
            </div>
            <div className="rounded-xl bg-orange-100/80 border border-orange-300 p-2.5">
              <span className="text-[10px] font-bold uppercase text-orange-700">Inner Loop (Active)</span>
              <div className="font-mono font-bold text-neutral-900 mt-0.5">
                {vm.loop_var} = {vm.current_value ?? 'done'}
              </div>
            </div>
          </div>
        )}

        {seq.length > 0 && (
          <div>
            <div className="text-[11px] font-semibold text-neutral-600 mb-1.5">
              Number / Item Sequence ({vm.iter_expr}):
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {seq.map((val, idx) => {
                const isCurrent = idx === activeIdx;
                const isVisited = vm.completed || idx < activeIdx;
                return (
                  <React.Fragment key={`${val}-${idx}`}>
                    <span
                      className={`px-3 py-1.5 rounded-xl font-mono text-xs font-bold border transition ${
                        isCurrent
                          ? 'bg-orange-600 text-white border-orange-600 scale-105 shadow-sm'
                          : isVisited
                          ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                          : 'bg-white text-neutral-600 border-neutral-200'
                      }`}
                    >
                      {val}
                    </span>
                    {idx < seq.length - 1 && <ArrowRight className="w-3.5 h-3.5 text-neutral-400" />}
                  </React.Fragment>
                );
              })}
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs bg-white rounded-xl border border-neutral-200 px-3 py-2">
          <span>
            Variable <strong className="font-mono text-orange-600">{vm.loop_var}</strong>:{' '}
            <strong>{vm.completed ? 'All items finished' : vm.current_value}</strong>
          </span>
          {typeof vm.remaining_iterations === 'number' && !vm.completed && (
            <span className="text-neutral-500">{vm.remaining_iterations} turn(s) left after this</span>
          )}
        </div>
      </div>
    );
  }

  if (kind === 'while_loop') {
    const isTrue = vm.condition_result === true;
    return (
      <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-orange-700">
            <RotateCw className="w-4 h-4" /> While Loop Cycle
          </span>
          <span
            className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
              isTrue ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'
            }`}
          >
            {isTrue ? `TRUE → Round #${vm.iteration}` : 'FALSE → Loop Stops'}
          </span>
        </div>

        <div className="grid grid-cols-3 gap-2 text-center text-[11px]">
          <div className="rounded-xl border-2 border-orange-500 bg-white p-2.5 font-semibold">
            <div className="text-orange-600">1. Check Condition</div>
            <div className="font-mono text-neutral-900 mt-1">{vm.evaluated_condition}</div>
          </div>
          <div className={`rounded-xl border p-2.5 ${isTrue ? 'border-emerald-400 bg-emerald-50 font-semibold' : 'border-neutral-200 bg-white opacity-50'}`}>
            <div className="text-emerald-700">2. Run Body</div>
            <div className="text-neutral-600 mt-1">{isTrue ? 'Entering lines inside' : 'Skipped'}</div>
          </div>
          <div className={`rounded-xl border p-2.5 ${isTrue ? 'border-orange-300 bg-white' : 'border-rose-300 bg-rose-50 font-semibold'}`}>
            <div className={isTrue ? 'text-neutral-700' : 'text-rose-700'}>
              {isTrue ? '3. Repeat Cycle' : '3. Exit Loop'}
            </div>
            <div className="text-neutral-500 mt-1">{isTrue ? 'Jump back up' : 'Done!'}</div>
          </div>
        </div>
      </div>
    );
  }

  if (kind === 'function_def' || kind === 'function_call' || kind === 'function_return') {
    return (
      <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-orange-700">
            <Cpu className="w-4 h-4" /> Function Machine: {vm.function_name}()
          </span>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-2 text-xs">
          <div className="rounded-xl bg-white border border-neutral-200 px-3 py-2 text-center">
            <div className="text-[10px] text-neutral-500">Inputs (Parameters)</div>
            <div className="font-mono font-bold text-neutral-900 mt-0.5">
              {kind === 'function_def'
                ? (vm.params || []).join(', ') || 'none'
                : kind === 'function_call'
                ? (vm.parameters || []).map((p: any) => `${p.name}=${p.value}`).join(', ') || 'none'
                : 'Completed work'}
            </div>
          </div>
          <ArrowRight className="w-4 h-4 text-orange-600" />
          <div className="rounded-xl bg-neutral-900 text-white px-4 py-2 text-center font-mono font-bold">
            {vm.function_name}()
          </div>
          <ArrowRight className="w-4 h-4 text-orange-600" />
          <div className="rounded-xl bg-emerald-600 text-white px-3 py-2 text-center">
            <div className="text-[10px] text-emerald-100">Output (Return)</div>
            <div className="font-mono font-bold mt-0.5">
              {kind === 'function_return' ? vm.return_value : kind === 'function_def' ? 'Saved recipe' : 'Running...'}
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (kind === 'data_structure_op') {
    return (
      <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4 space-y-2.5">
        <div className="text-xs font-bold uppercase tracking-wider text-orange-700 flex items-center gap-1.5">
          <Box className="w-4 h-4" /> Changing {vm.structure_name} ({vm.operation})
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs font-mono">
          <div className="rounded-xl bg-white border border-neutral-200 p-2.5">
            <div className="text-[10px] font-sans font-semibold text-neutral-500 uppercase">Before</div>
            <div className="text-neutral-700 mt-1 break-all">{vm.before_repr || '...'}</div>
          </div>
          <div className="rounded-xl bg-emerald-50 border border-emerald-300 p-2.5">
            <div className="text-[10px] font-sans font-semibold text-emerald-700 uppercase">After</div>
            <div className="text-neutral-900 font-bold mt-1 break-all">{vm.after_repr || '...'}</div>
          </div>
        </div>
      </div>
    );
  }

  if (kind === 'io_output') {
    return (
      <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4 space-y-2.5">
        <div className="text-xs font-bold uppercase tracking-wider text-orange-700 flex items-center gap-1.5">
          <Monitor className="w-4 h-4" /> How Print Builds Your Output
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-xl bg-white border border-neutral-200 px-3 py-1.5 font-mono">
            print({vm.expression_raw})
          </span>
          <ArrowRight className="w-4 h-4 text-orange-600" />
          <span className="rounded-xl bg-white border border-orange-200 px-3 py-1.5 font-mono text-orange-700">
            evaluates → {vm.evaluated_text}
          </span>
          <ArrowRight className="w-4 h-4 text-orange-600" />
          <span className="rounded-xl bg-neutral-900 text-emerald-300 px-3 py-1.5 font-mono font-bold">
            {vm.step_output || '(blank line)'}
          </span>
        </div>
      </div>
    );
  }

  if (kind === 'io_input') {
    return (
      <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4 space-y-2">
        <div className="text-xs font-bold uppercase tracking-wider text-orange-700 flex items-center gap-1.5">
          <Keyboard className="w-4 h-4" /> Keyboard Input → Variable Box
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-xl bg-white border border-neutral-200 px-3 py-1.5">
            Typed input: <strong className="font-mono">{vm.received_value}</strong>
          </span>
          <ArrowRight className="w-4 h-4 text-orange-600" />
          <span className="rounded-xl bg-orange-600 text-white px-3 py-1.5 font-semibold">
            Saved in box <code>{vm.target_var}</code>
          </span>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4 flex items-center justify-between gap-3">
      <div>
        <div className="text-xs font-bold uppercase tracking-wider text-orange-700 flex items-center gap-1.5">
          <Sparkles className="w-4 h-4" /> Active Line #{step.line}
        </div>
        <code className="text-sm font-mono font-bold text-neutral-900 mt-1 block">
          {step.source_line.trim() || `Line ${step.line}`}
        </code>
      </div>
    </div>
  );
};

export const BeginnerVariableBoxes: React.FC<{ changes: TeachingVariableChange[] }> = ({ changes }) => {
  if (!changes || changes.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-neutral-300 p-6 text-center text-xs text-neutral-500">
        No variable boxes have been created yet at this step.
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      {changes.map((v) => {
        const isChanged = v.status === 'created' || v.status === 'updated';
        const isList = v.type === 'list' && Array.isArray(v.value);
        const isTuple = v.type === 'tuple' && Array.isArray(v.value);
        const isSet = v.type === 'set' && Array.isArray(v.value);
        const isDict = v.type === 'dict' && v.value && typeof v.value === 'object' && !Array.isArray(v.value);
        const isStr = v.type === 'str' && typeof v.value === 'string' && v.value.length <= 16;

        return (
          <div
            key={v.name}
            className={`rounded-2xl border p-3.5 transition-all duration-300 ${
              isChanged
                ? 'border-orange-400 bg-orange-50/60 ring-2 ring-orange-200 shadow-sm'
                : 'border-neutral-200 bg-white'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-sm font-bold text-neutral-900">{v.name}</span>
              <div className="flex items-center gap-1.5">
                {v.status === 'created' && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-700">
                    NEW BOX
                  </span>
                )}
                {v.status === 'updated' && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-orange-600 text-white">
                    UPDATED
                  </span>
                )}
              </div>
            </div>

            {v.status === 'updated' && v.before !== null && v.before !== undefined && (
              <div className="text-[11px] text-neutral-500 font-mono mt-1 flex items-center gap-1">
                <span className="line-through">{v.before}</span>
                <ArrowRight className="w-3 h-3 text-orange-600" />
                <span className="font-bold text-orange-700">{v.after}</span>
              </div>
            )}

            <div className="mt-2">
              {isList || isTuple ? (
                <div className="flex flex-wrap gap-1">
                  {v.value.slice(0, 8).map((item: any, idx: number) => (
                    <div key={idx} className="rounded-lg border border-neutral-200 bg-white px-2 py-1 text-center font-mono text-xs">
                      <div className="text-[9px] text-orange-600 font-bold">[{idx}]</div>
                      <div>{JSON.stringify(item)}</div>
                    </div>
                  ))}
                  {v.value.length === 0 && <span className="text-xs font-mono text-neutral-400">{isTuple ? '()' : '[]'}</span>}
                </div>
              ) : isSet ? (
                <div className="flex flex-wrap gap-1">
                  {v.value.slice(0, 8).map((item: any, idx: number) => (
                    <span key={idx} className="rounded-full bg-orange-100 text-orange-800 px-2 py-0.5 text-xs font-mono">
                      {JSON.stringify(item)}
                    </span>
                  ))}
                </div>
              ) : isDict ? (
                <div className="space-y-1 text-xs font-mono">
                  {Object.entries(v.value).slice(0, 5).map(([k, val]) => (
                    <div key={k} className="flex items-center justify-between bg-white border border-neutral-200 rounded-lg px-2 py-1">
                      <span className="text-orange-700 font-bold">{k}</span>
                      <span className="text-neutral-800">{JSON.stringify(val)}</span>
                    </div>
                  ))}
                </div>
              ) : isStr ? (
                <div className="space-y-1">
                  <div className="font-mono text-base font-bold text-neutral-900">{v.after}</div>
                  <div className="flex flex-wrap gap-0.5">
                    {v.value.split('').map((ch: string, idx: number) => (
                      <span key={idx} className="px-1 py-0.5 rounded bg-neutral-100 border border-neutral-200 text-[10px] font-mono">
                        <span className="text-neutral-400 mr-0.5">{idx}:</span>
                        {ch === ' ' ? '␣' : ch}
                      </span>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="font-mono text-lg font-bold text-neutral-900 break-all">{v.after}</div>
              )}
            </div>

            <div className="mt-2">
              <span className={`inline-block px-2 py-0.5 rounded-md border text-[10px] font-semibold ${friendlyTypeBadgeColor(v.type)}`}>
                Type: {v.friendly_type}
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
};

export const TeacherExplanationPanel: React.FC<{ step: TeachingStep }> = ({ step }) => {
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    setSelectedIdx(null);
    setChecked(false);
  }, [step.step, step.checkpoint?.id]);

  const cp = step.checkpoint;
  const isCorrect = cp && checked && selectedIdx === cp.correct_index;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-orange-100 text-orange-700 text-[11px] font-bold">
              <BookOpen className="w-3 h-3" /> {step.concept_badge}
            </span>
            <h2 className="text-lg font-bold text-neutral-900 mt-1.5">{step.title}</h2>
          </div>
          <span className="text-xs font-mono bg-neutral-100 text-neutral-700 px-2 py-1 rounded-lg shrink-0">
            Line {step.line}
          </span>
        </div>

        <div className="space-y-3 text-sm leading-relaxed">
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-orange-600">
              1. What does this line mean?
            </div>
            <p className="text-neutral-900 mt-0.5">{step.what_line_means}</p>
          </div>

          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-neutral-500">
              2. What is Python doing right now?
            </div>
            <p className="text-neutral-800 mt-0.5">{step.what_python_doing}</p>
          </div>

          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-neutral-500">
              3. Why do we write this?
            </div>
            <p className="text-neutral-700 mt-0.5">{step.why_written}</p>
          </div>

          <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3 space-y-1.5 text-xs">
            <div className="font-bold text-neutral-800 flex items-center gap-1.5">
              <ArrowDown className="w-3.5 h-3.5 text-orange-600" /> What happens next?
            </div>
            <p className="text-neutral-700">{step.what_happens_after}</p>
            <p className="text-neutral-500">{step.what_happens_next}</p>
          </div>

          <div className="rounded-xl bg-orange-50/70 border border-orange-200 p-3 text-xs space-y-1">
            <div className="font-bold text-orange-800 flex items-center gap-1.5">
              <Lightbulb className="w-3.5 h-3.5 text-orange-600" /> Teacher&apos;s Tip &amp; Example
            </div>
            <p className="text-neutral-800">{step.teacher_tip}</p>
            <p className="text-neutral-600 italic">Example: {step.real_world_example}</p>
          </div>
        </div>
      </div>

      {cp && (
        <div className="rounded-2xl border-2 border-orange-300 bg-white p-4 shadow-sm space-y-3">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-orange-700">
            <HelpCircle className="w-4 h-4" /> Quick Check — Test Your Understanding
          </div>
          <p className="text-sm font-semibold text-neutral-900">{cp.question}</p>
          <div className="space-y-1.5">
            {cp.options.map((opt, idx) => (
              <label
                key={idx}
                className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs cursor-pointer transition ${
                  selectedIdx === idx
                    ? 'border-orange-500 bg-orange-50 font-semibold'
                    : 'border-neutral-200 hover:bg-neutral-50'
                }`}
              >
                <input
                  type="radio"
                  name={cp.id}
                  checked={selectedIdx === idx}
                  onChange={() => {
                    setSelectedIdx(idx);
                    setChecked(false);
                  }}
                />
                <span>{opt}</span>
              </label>
            ))}
          </div>

          <button
            type="button"
            disabled={selectedIdx === null}
            onClick={() => setChecked(true)}
            className="w-full rounded-xl bg-orange-600 hover:bg-orange-700 disabled:opacity-40 text-white py-2 text-xs font-semibold transition"
          >
            Check Answer
          </button>

          {checked && (
            <div
              className={`rounded-xl p-3 text-xs space-y-1 ${
                isCorrect ? 'bg-emerald-50 border border-emerald-200 text-emerald-900' : 'bg-amber-50 border border-amber-200 text-amber-900'
              }`}
            >
              <div className="font-bold">
                {isCorrect ? 'Great job! That is correct.' : 'Not quite — here is why:'}
              </div>
              <p>{cp.explanation}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
