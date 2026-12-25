import React from 'react';
import { ArrowDown, ArrowRight, ArrowUp, History, Play } from 'lucide-react';
import { CallFrameInfo, TeachingStep } from './LearnModeVisuals';

interface ScopeFlowCanvasProps {
  step: TeachingStep;
  historySteps: TeachingStep[];
  currentIndex: number;
  onJumpToStep: (idx: number) => void;
  learnMode?: boolean;
}

const renderCompactValue = (val: any, typeName: string, reprStr: string) => {
  if ((typeName === 'list' || typeName === 'tuple') && Array.isArray(val)) {
    return (
      <div className="flex flex-wrap gap-1">
        {val.slice(0, 6).map((item, idx) => (
          <span
            key={idx}
            className="inline-flex items-center gap-1 rounded border border-neutral-200 bg-neutral-50 px-1.5 py-0.5 font-mono text-[11px]"
          >
            <span className="text-[9px] font-bold text-orange-600">{idx}:</span>
            <span className="text-neutral-900">{JSON.stringify(item)}</span>
          </span>
        ))}
        {val.length === 0 && <span className="font-mono text-xs text-neutral-400">{typeName === 'tuple' ? '()' : '[]'}</span>}
      </div>
    );
  }
  if (typeName === 'dict' && val && typeof val === 'object' && !Array.isArray(val)) {
    const entries = Object.entries(val).slice(0, 5);
    return (
      <div className="flex flex-wrap gap-1">
        {entries.length === 0 ? (
          <span className="font-mono text-xs text-neutral-400">{'{}'}</span>
        ) : (
          entries.map(([k, v]) => (
            <span key={k} className="rounded border border-orange-200 bg-orange-50 px-1.5 py-0.5 font-mono text-[11px]">
              <strong className="text-orange-700">{k}</strong>: {JSON.stringify(v)}
            </span>
          ))
        )}
      </div>
    );
  }
  if (typeName === 'set' && Array.isArray(val)) {
    return (
      <div className="flex flex-wrap gap-1">
        {val.slice(0, 6).map((item, idx) => (
          <span key={idx} className="rounded-full bg-orange-50 border border-orange-200 px-2 py-0.5 font-mono text-[11px] text-orange-800">
            {JSON.stringify(item)}
          </span>
        ))}
      </div>
    );
  }
  return <span className="font-mono text-xs font-semibold text-neutral-900 break-all">{reprStr}</span>;
};

export const ScopeFlowCanvas: React.FC<ScopeFlowCanvasProps> = ({
  step,
  historySteps,
  currentIndex,
  onJumpToStep,
  learnMode = true,
}) => {
  const stack: CallFrameInfo[] =
    step.call_stack && step.call_stack.length > 0
      ? step.call_stack
      : [
          {
            frame_id: 'main',
            function: '<module>',
            call_signature: 'Main Block',
            line: step.line,
            variables: step.globals || {},
          },
        ];

  const mainFrame = stack.find((f) => f.function === '<module>') || stack[0];
  const functionFrames = stack.filter((f) => f.frame_id !== mainFrame.frame_id && f.function !== '<module>');

  // Keep global variables updated on main block even when inside a function call
  const mainVars =
    step.function === '<module>'
      ? Object.fromEntries(
          step.variable_changes.map((c) => [
            c.name,
            { type: c.type || 'value', repr: c.after || '', value: c.value },
          ]),
        )
      : step.globals || mainFrame.variables || {};

  const changedSet = new Set(
    step.variable_changes.filter((c) => c.status !== 'unchanged').map((c) => c.name),
  );
  const createdSet = new Set(
    step.variable_changes.filter((c) => c.status === 'created').map((c) => c.name),
  );

  const isMainActive = step.function === '<module>';
  const activeFrameId = step.active_frame_id || (isMainActive ? mainFrame.frame_id : functionFrames[functionFrames.length - 1]?.frame_id);

  return (
    <div className="space-y-3">
      {/* Execution Canvas Header */}
      <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-neutral-100 pb-2.5">
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-orange-600 text-white text-[11px] font-bold">
              <Play className="w-3 h-3" /> Line {step.line}
            </span>
            <code className="font-mono text-xs font-semibold text-neutral-800 bg-neutral-100 px-2 py-0.5 rounded truncate max-w-[260px]">
              {step.source_line.trim() || `Line ${step.line}`}
            </code>
          </div>
          <span className="text-[11px] font-semibold text-neutral-500">
            Execution Canvas
          </span>
        </div>

        {/* Scope & Call-Flow Diagram (Inspired by Programiz Call Graph in DRISHTI Orange/White Theme) */}
        <div className="rounded-xl bg-[#F8FAFC] border border-neutral-200 p-4 space-y-3 overflow-x-auto">
          <div className="flex flex-col lg:flex-row lg:items-start gap-4">
            {/* MAIN BLOCK (Global Scope) */}
            <div
              className={`min-w-[210px] flex-1 rounded-xl border-2 border-dashed p-3.5 bg-white transition-all ${
                isMainActive
                  ? 'border-orange-500 ring-2 ring-orange-200 shadow-sm'
                  : 'border-neutral-300'
              }`}
            >
              <div className="flex items-center justify-between gap-2 mb-2.5">
                <span className="text-xs font-bold text-neutral-900">Main Block</span>
                <span className="px-2 py-0.5 rounded-md bg-neutral-100 text-[10px] font-semibold text-neutral-600">
                  Global Variables
                </span>
              </div>

              {Object.keys(mainVars).length === 0 ? (
                <p className="text-[11px] text-neutral-400 italic py-2">No global variables yet</p>
              ) : (
                <div className="divide-y divide-neutral-100 border border-neutral-200 rounded-lg overflow-hidden bg-white">
                  {Object.entries(mainVars).map(([vname, vmeta]: [string, any]) => {
                    const isChanged = isMainActive && changedSet.has(vname);
                    const isNew = isMainActive && createdSet.has(vname);
                    return (
                      <div
                        key={vname}
                        className={`px-2.5 py-2 flex items-center justify-between gap-3 text-xs transition-colors ${
                          isChanged ? 'bg-orange-50' : ''
                        }`}
                      >
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="font-mono font-bold text-neutral-800">{vname}</span>
                          {isNew && (
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-emerald-100 text-emerald-700">
                              NEW
                            </span>
                          )}
                          {isChanged && !isNew && (
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-orange-600 text-white">
                              UPDATED
                            </span>
                          )}
                        </div>
                        <div className="text-right">
                          {renderCompactValue(vmeta.value, vmeta.type, vmeta.repr)}
                          {!learnMode && vmeta.object_id && (
                            <div className="text-[9px] font-mono text-neutral-400">{vmeta.object_id}</div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* FUNCTION CALL CHAIN (Connected Frames with Calling / Returning Arrows) */}
            {functionFrames.length > 0 && (
              <div className="flex-1 min-w-[230px] flex flex-col items-stretch gap-2">
                {functionFrames.map((frame, fIdx) => {
                  const isFrameActive =
                    frame.frame_id === activeFrameId ||
                    (!activeFrameId && fIdx === functionFrames.length - 1);
                  const isCallingThis = step.calling?.to_frame_id === frame.frame_id;
                  const isReturningFromThis = step.returning?.from_frame_id === frame.frame_id;
                  const frameVars =
                    isFrameActive && step.event === 'line'
                      ? Object.fromEntries(
                          step.variable_changes.map((c) => [
                            c.name,
                            { type: c.type || 'value', repr: c.after || '', value: c.value },
                          ]),
                        )
                      : frame.variables || {};

                  return (
                    <React.Fragment key={frame.frame_id || `${frame.function}-${fIdx}`}>
                      {/* Connector Arrow */}
                      <div className="flex items-center justify-center gap-2 py-0.5">
                        {isReturningFromThis ? (
                          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-100 border border-emerald-300 text-emerald-800 text-[11px] font-bold animate-pulse">
                            <ArrowUp className="w-3.5 h-3.5" />
                            Returns {step.returning?.return_repr}
                          </div>
                        ) : (
                          <div
                            className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
                              isCallingThis
                                ? 'bg-orange-100 border-orange-300 text-orange-800 animate-pulse'
                                : 'bg-white border-neutral-200 text-neutral-600'
                            }`}
                          >
                            {fIdx === 0 ? (
                              <ArrowRight className="w-3 h-3 text-orange-600 hidden lg:inline" />
                            ) : (
                              <ArrowDown className="w-3 h-3 text-orange-600" />
                            )}
                            <span>
                              Calls {frame.call_signature || `${frame.function}()`}
                            </span>
                          </div>
                        )}
                      </div>

                      {/* Function Frame Box */}
                      <div
                        className={`rounded-xl border-2 border-dashed p-3 bg-white transition-all ${
                          isReturningFromThis
                            ? 'border-emerald-500 ring-2 ring-emerald-200 shadow-sm'
                            : isFrameActive
                            ? 'border-orange-500 ring-2 ring-orange-200 shadow-sm'
                            : 'border-neutral-300 opacity-90'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 mb-2">
                          <div>
                            <span className="text-[10px] font-bold uppercase tracking-wider text-orange-600 block">
                              function
                            </span>
                            <span className="font-mono text-xs font-bold text-neutral-900">
                              {frame.call_signature || `${frame.function}()`}
                            </span>
                          </div>
                          <span className="text-[10px] font-mono bg-neutral-100 px-2 py-0.5 rounded text-neutral-600">
                            Line {frame.line}
                          </span>
                        </div>

                        {Object.keys(frameVars).length === 0 ? (
                          <p className="text-[11px] text-neutral-400 italic">No local variables</p>
                        ) : (
                          <div className="divide-y divide-neutral-100 border border-neutral-200 rounded-lg overflow-hidden bg-white">
                            {Object.entries(frameVars).map(([vname, vmeta]: [string, any]) => {
                              const isChanged = isFrameActive && changedSet.has(vname);
                              return (
                                <div
                                  key={vname}
                                  className={`px-2.5 py-1.5 flex items-center justify-between gap-2 text-xs ${
                                    isChanged ? 'bg-orange-50' : ''
                                  }`}
                                >
                                  <span className="font-mono font-bold text-neutral-800">{vname}</span>
                                  <div>{renderCompactValue(vmeta.value, vmeta.type, vmeta.repr)}</div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    </React.Fragment>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Clickable Execution History Trail */}
        {historySteps.length > 0 && (
          <div className="pt-1">
            <div className="text-[10px] font-bold uppercase tracking-wider text-neutral-400 flex items-center gap-1 mb-1.5">
              <History className="w-3 h-3 text-orange-600" /> Execution History (click any step to jump)
            </div>
            <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
              {historySteps.slice(Math.max(0, currentIndex - 7), currentIndex + 1).map((hs) => {
                const realIdx = hs.step - 1;
                const isActive = realIdx === currentIndex;
                return (
                  <button
                    key={hs.step}
                    type="button"
                    onClick={() => onJumpToStep(realIdx)}
                    className={`shrink-0 px-2 py-1 rounded-lg font-mono text-[11px] border transition ${
                      isActive
                        ? 'bg-orange-600 text-white border-orange-600 font-bold'
                        : 'bg-neutral-50 hover:bg-orange-50 text-neutral-700 border-neutral-200'
                    }`}
                    title={hs.source_line.trim()}
                  >
                    #{hs.step} L{hs.line}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
