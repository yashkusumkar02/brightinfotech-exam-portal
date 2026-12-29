import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Code2,
  Database,
  Eye,
  Flame,
  Lightbulb,
  Lock,
  Play,
  Sparkles,
  Table2,
  Target,
} from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { AnalyticsStepVisualizer } from '../components/AnalyticsStepVisualizer';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

const MASTERY_TONES: Record<string, string> = {
  not_started: 'bg-neutral-100 text-neutral-600',
  learning: 'bg-sky-100 text-sky-800',
  practicing: 'bg-indigo-100 text-indigo-800',
  needs_improvement: 'bg-rose-100 text-rose-700',
  proficient: 'bg-emerald-100 text-emerald-700',
};

const MODULE_STATUS_BADGE: Record<string, string> = {
  locked: 'bg-neutral-200 text-neutral-600',
  available: 'bg-orange-100 text-orange-800',
  in_progress: 'bg-sky-100 text-sky-800',
  completed: 'bg-emerald-100 text-emerald-700',
  needs_improvement: 'bg-rose-100 text-rose-700',
};

export const StudentDataAnalyticsPage: React.FC = () => {
  const { user, loading: authLoading } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [accessDeniedReason, setAccessDeniedReason] = useState<string | null>(null);
  const [dash, setDash] = useState<any>(null);
  const [activeModule, setActiveModule] = useState<any | null>(null);
  const [loadingModule, setLoadingModule] = useState(false);

  // Interactive 6-Section Lesson State
  const [vizCode, setVizCode] = useState('');
  const [vizResult, setVizResult] = useState<any | null>(null);
  const [runningViz, setRunningViz] = useState(false);
  const [predictChoice, setPredictChoice] = useState('');
  const [predictFeedback, setPredictFeedback] = useState<any | null>(null);

  const loadDashboard = async () => {
    setLoading(true);
    setAccessDeniedReason(null);
    try {
      const res = await apiRequest<any>('/student/analytics/dashboard');
      setDash(res);
    } catch (err: any) {
      const msg = err?.message || 'Data Analytics Practice is not enabled for your batch or account.';
      setAccessDeniedReason(msg);
      showToast(msg, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (authLoading) return;
    if (user?.data_analytics_access && !user.data_analytics_access.has_access) {
      setAccessDeniedReason('Data Analytics Practice is not enabled for your batch or account.');
      setLoading(false);
      return;
    }
    loadDashboard();
  }, [authLoading, user?.id, user?.data_analytics_access?.has_access]);

  const runVisualDemo = async (codeToRun: string) => {
    if (!codeToRun.trim()) return;
    setRunningViz(true);
    try {
      const res = await apiRequest<any>('/student/analytics/visualize', {
        method: 'POST',
        body: JSON.stringify({ code: codeToRun }),
      });
      setVizResult(res);
    } catch (err: any) {
      showToast(err.message || 'Visual trace failed', 'error');
    } finally {
      setRunningViz(false);
    }
  };

  const openModule = async (modId: string) => {
    setLoadingModule(true);
    setPredictChoice('');
    setPredictFeedback(null);
    setVizResult(null);
    try {
      const res = await apiRequest<any>(`/student/analytics/modules/${modId}`);
      setActiveModule(res);
      const firstLesson = res.lessons?.[0];
      if (firstLesson?.example_code) {
        setVizCode(firstLesson.example_code);
        await runVisualDemo(firstLesson.example_code);
      }
    } catch (err: any) {
      showToast(err.message || 'This module is currently locked.', 'error');
    } finally {
      setLoadingModule(false);
    }
  };

  const handlePredictSubmit = async (lessonId: string) => {
    if (!predictChoice) return;
    try {
      const res = await apiRequest<any>(`/student/analytics/lessons/${lessonId}/predict-check`, {
        method: 'POST',
        body: JSON.stringify({ selected_answer: predictChoice }),
      });
      setPredictFeedback(res);
    } catch (err: any) {
      showToast(err.message || 'Failed to check prediction', 'error');
    }
  };

  if (loading || authLoading) return <LoadingSpinner label="Loading Data Analytics Practice..." />;

  if (accessDeniedReason) {
    return (
      <div className="max-w-xl mx-auto mt-10 rounded-2xl border border-rose-200 bg-white p-8 shadow-sm text-center space-y-4">
        <div className="w-12 h-12 rounded-2xl bg-rose-50 text-rose-600 flex items-center justify-center mx-auto">
          <Lock className="w-6 h-6" />
        </div>
        <h1 className="text-xl font-bold text-neutral-900">Access Restricted</h1>
        <p className="text-sm text-neutral-600">{accessDeniedReason}</p>
        <button
          type="button"
          onClick={() => navigate('/student/dashboard')}
          className="inline-flex items-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-5 py-2.5 text-xs font-semibold"
        >
          <ArrowLeft className="w-4 h-4" /> Return to Dashboard
        </button>
      </div>
    );
  }

  if (activeModule) {
    const lesson = activeModule.lessons?.[0];
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => setActiveModule(null)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-200 bg-white hover:bg-neutral-50 px-3.5 py-2 text-xs font-semibold text-neutral-700"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Data Analytics Roadmap
          </button>
          <span className="px-3 py-1 rounded-full bg-orange-100 text-orange-800 text-xs font-bold uppercase">
            {activeModule.module.library} • Stage {activeModule.module.stage_number}
          </span>
        </div>

        <div className="rounded-2xl border border-neutral-200 bg-white p-6 shadow-sm space-y-2">
          <h1 className="text-2xl font-bold text-neutral-900">{activeModule.module.title}</h1>
          <p className="text-sm text-neutral-600">{activeModule.module.description}</p>
          {activeModule.taught_topics?.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-2">
              <span className="text-xs font-bold text-neutral-500 mr-1">Taught Topics:</span>
              {activeModule.taught_topics.map((t: any) => (
                <span key={t.id} className="px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold">
                  {t.name}
                </span>
              ))}
            </div>
          )}
        </div>

        {loadingModule ? (
          <LoadingSpinner label="Loading Lesson Experience..." />
        ) : (
          <>
            {lesson && (
              <div className="space-y-5">
                {/* Section A – Understand the Concept */}
                <div className="rounded-2xl border border-neutral-200 bg-white p-6 shadow-sm space-y-4">
                  <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-orange-600">
                    <BookOpen className="w-4 h-4" /> Section A — Understand the Concept
                  </div>
                  <h2 className="text-xl font-bold text-neutral-900">{lesson.title}</h2>
                  <div className="grid md:grid-cols-3 gap-4 text-xs">
                    <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-4 space-y-1">
                      <div className="font-bold text-neutral-900">What is it?</div>
                      <p className="text-neutral-600 leading-relaxed">{lesson.concept_what}</p>
                    </div>
                    <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-4 space-y-1">
                      <div className="font-bold text-neutral-900">Why do we use it?</div>
                      <p className="text-neutral-600 leading-relaxed">{lesson.concept_why}</p>
                    </div>
                    <div className="rounded-xl bg-orange-50/70 border border-orange-200 p-4 space-y-1">
                      <div className="font-bold text-orange-900">Real-Life Analogy</div>
                      <p className="text-orange-950/80 leading-relaxed">{lesson.analogy}</p>
                    </div>
                  </div>
                </div>

                {/* Section B – Live Step-by-Step Code & Data Visualizer */}
                <AnalyticsStepVisualizer
                  code={vizCode}
                  onCodeChange={setVizCode}
                  lessonDefaultCode={lesson.example_code}
                  lineExplanations={lesson.line_explanations || []}
                  vizResult={vizResult}
                  runningViz={runningViz}
                  onRunVisualize={runVisualDemo}
                />

                {/* Section C – Predict the Output */}
                {lesson.predict_code && (
                  <div className="rounded-2xl border border-neutral-200 bg-white p-6 shadow-sm space-y-3">
                    <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-orange-600">
                      <Sparkles className="w-4 h-4" /> Section C — Predict the Output
                    </div>
                    <pre className="rounded-xl bg-neutral-900 text-amber-200 font-mono text-xs p-4 overflow-x-auto">{lesson.predict_code}</pre>
                    <div className="grid sm:grid-cols-2 gap-2">
                      {(lesson.predict_options || []).map((opt: string) => (
                        <button
                          key={opt}
                          type="button"
                          onClick={() => setPredictChoice(opt)}
                          className={`rounded-xl border px-3.5 py-2.5 text-left text-xs font-mono transition ${
                            predictChoice === opt ? 'border-orange-500 bg-orange-50 text-orange-900 font-bold' : 'border-neutral-200 hover:bg-neutral-50'
                          }`}
                        >
                          {opt}
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      onClick={() => handlePredictSubmit(lesson.id)}
                      className="rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-4 py-2 text-xs font-semibold"
                    >
                      Check My Prediction
                    </button>
                    {predictFeedback && (
                      <div className={`rounded-xl border p-3 text-xs ${predictFeedback.is_correct ? 'border-emerald-200 bg-emerald-50 text-emerald-900' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
                        <strong>{predictFeedback.is_correct ? 'Correct!' : `Answer: ${predictFeedback.correct_answer}`}</strong> — {predictFeedback.explanation}
                      </div>
                    )}
                  </div>
                )}

                {/* Section D & E – Assigned Module Practice Exercises */}
                <div className="rounded-2xl border border-neutral-200 bg-white p-6 shadow-sm space-y-4">
                  <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-orange-600">
                    <Code2 className="w-4 h-4" /> Section D — Guided &amp; Independent Practice Exercises
                  </div>
                  {(activeModule.questions || []).length === 0 ? (
                    <p className="text-xs text-neutral-500">No published exercises assigned inside this module yet.</p>
                  ) : (
                    <div className="grid md:grid-cols-2 gap-3">
                      {activeModule.questions.map((q: any) => (
                        <div key={q.id} className="rounded-xl border border-neutral-200 p-4 flex items-center justify-between gap-3 hover:border-orange-300 transition">
                          <div className="space-y-1">
                            <div className="flex items-center gap-1.5 text-[11px]">
                              <span className="px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 font-semibold capitalize">{q.difficulty}</span>
                              <span className="px-2 py-0.5 rounded-full bg-neutral-100 text-neutral-700 capitalize">{q.question_type.replace(/_/g, ' ')}</span>
                              {q.completion_status === 'completed' && (
                                <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-bold">Completed</span>
                              )}
                            </div>
                            <div className="font-bold text-sm text-neutral-900">{q.title}</div>
                          </div>
                          <button
                            type="button"
                            onClick={() => navigate(`/student/data-analytics/workspace/${q.id}`)}
                            className="inline-flex items-center gap-1 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-3.5 py-2 text-xs font-semibold shrink-0"
                          >
                            {q.completion_status === 'completed' ? 'Review' : 'Practice'} <ArrowRight className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Section F – Topic Summary */}
                <div className="rounded-2xl border border-neutral-200 bg-white p-6 shadow-sm space-y-3">
                  <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-orange-600">
                    <CheckCircle2 className="w-4 h-4" /> Section F — Topic Summary &amp; Common Mistakes
                  </div>
                  <div className="grid md:grid-cols-2 gap-4 text-xs">
                    <ul className="space-y-1.5 list-disc list-inside text-neutral-700">
                      {(lesson.summary_takeaways || []).map((t: string, i: number) => (
                        <li key={i}>{t}</li>
                      ))}
                    </ul>
                    <ul className="space-y-1.5 list-disc list-inside text-rose-700">
                      {(lesson.common_mistakes || []).map((m: string, i: number) => (
                        <li key={i}>{m}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-orange-600">
          <Database className="w-3.5 h-3.5" /> Python for Data Analytics
        </span>
        <h1 className="text-2xl font-bold text-neutral-900 mt-1">Data Analytics Learning &amp; Practice</h1>
        <p className="text-sm text-neutral-500">
          Understand → Visualize → Guided Practice → Independent Coding → Real-World Datasets.
        </p>
      </div>

      {/* Personal Progress Summary (No competitive leaderboards) */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="rounded-2xl border border-neutral-200 bg-white p-4">
          <div className="text-[11px] font-bold uppercase text-neutral-500">Assigned Exercises</div>
          <div className="mt-1 text-2xl font-bold text-neutral-900">{dash?.summary?.total_assigned_questions ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-neutral-200 bg-white p-4">
          <div className="text-[11px] font-bold uppercase text-emerald-700">Completed</div>
          <div className="mt-1 text-2xl font-bold text-emerald-700">{dash?.summary?.completed_questions ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-neutral-200 bg-white p-4">
          <div className="text-[11px] font-bold uppercase text-amber-700">Pending</div>
          <div className="mt-1 text-2xl font-bold text-amber-700">{dash?.summary?.pending_questions ?? 0}</div>
        </div>
        <div className="rounded-2xl border border-neutral-200 bg-white p-4">
          <div className="text-[11px] font-bold uppercase text-neutral-500">Correct / Incorrect</div>
          <div className="mt-1 text-2xl font-bold text-neutral-900">
            <span className="text-emerald-700">{dash?.summary?.correct_answers ?? 0}</span> /{' '}
            <span className="text-rose-600">{dash?.summary?.incorrect_answers ?? 0}</span>
          </div>
        </div>
        <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4">
          <div className="text-[11px] font-bold uppercase text-orange-700 flex items-center gap-1">
            <Flame className="w-3.5 h-3.5" /> Practice Streak
          </div>
          <div className="mt-1 text-2xl font-bold text-orange-700">{dash?.summary?.practice_streak ?? 0}</div>
        </div>
      </div>

      {/* Adaptive Recommendations & Topic Mastery */}
      {((dash?.recommendations || []).length > 0 || (dash?.topic_mastery || []).length > 0) && (
        <div className="grid lg:grid-cols-2 gap-4">
          <div className="rounded-2xl border border-orange-200 bg-white p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-bold text-neutral-900">
              <Lightbulb className="w-4 h-4 text-orange-600" /> Recommended Next Practice
            </div>
            {(dash?.recommendations || []).map((rec: any, i: number) => (
              <div key={i} className="rounded-xl border border-orange-200/70 bg-orange-50/40 p-3.5 flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-0.5 text-xs">
                  <div className="font-bold text-orange-900">{rec.topic_name}</div>
                  <p className="text-neutral-700">{rec.message}</p>
                </div>
                {rec.recommended_question_id && (
                  <button
                    type="button"
                    onClick={() => navigate(`/student/data-analytics/workspace/${rec.recommended_question_id}`)}
                    className="rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-3 py-1.5 text-xs font-semibold"
                  >
                    Open Exercise
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="rounded-2xl border border-neutral-200 bg-white p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-bold text-neutral-900">
              <Target className="w-4 h-4 text-orange-600" /> Topic-Wise Mastery
            </div>
            {(dash?.topic_mastery || []).length === 0 ? (
              <p className="text-xs text-neutral-500">Complete practice exercises to build your topic mastery profile.</p>
            ) : (
              <div className="space-y-2">
                {dash.topic_mastery.map((tm: any) => (
                  <div key={tm.topic_id} className="rounded-xl border border-neutral-200 p-3 flex items-center justify-between gap-2 text-xs">
                    <div>
                      <div className="font-bold text-neutral-900">{tm.topic_name}</div>
                      <div className="text-neutral-500">{tm.recommended_action}</div>
                    </div>
                    <span className={`px-2.5 py-0.5 rounded-full font-bold capitalize shrink-0 ${MASTERY_TONES[tm.mastery_status] || 'bg-neutral-100'}`}>
                      {tm.mastery_status.replace(/_/g, ' ')} ({tm.accuracy_pct}%)
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Assigned Practice Sets */}
      <div className="space-y-3">
        <h2 className="text-lg font-bold text-neutral-900">Assigned Practice Sets</h2>
        {(dash?.practice_sets || []).length === 0 ? (
          <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-8 text-center text-sm text-neutral-500">
            No Data Analytics practice sets have been published and assigned to your batch yet.
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-4">
            {dash.practice_sets.map((ps: any) => (
              <div key={ps.id} className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm space-y-3">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="px-2.5 py-0.5 rounded-full bg-orange-100 text-orange-800 font-bold uppercase">{ps.library} • {ps.practice_level.replace(/_/g, ' ')}</span>
                  <span className="font-semibold text-neutral-600">{ps.completed_questions}/{ps.total_questions} Completed</span>
                </div>
                <h3 className="text-base font-bold text-neutral-900">{ps.title}</h3>
                <p className="text-xs text-neutral-600">{ps.description}</p>
                <div className="space-y-1.5 pt-1">
                  {(ps.questions || []).map((q: any) => (
                    <div key={q.id} className="rounded-xl border border-neutral-200 px-3 py-2 flex items-center justify-between gap-2 text-xs">
                      <div className="min-w-0">
                        <div className="font-semibold text-neutral-900 truncate">{q.title}</div>
                        <div className="text-[11px] text-neutral-500">{q.topic_name} • {q.difficulty}</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => navigate(`/student/data-analytics/workspace/${q.id}`)}
                        className="rounded-lg bg-orange-600 hover:bg-orange-700 text-white px-3 py-1 font-semibold shrink-0"
                      >
                        {q.completion_status === 'completed' ? 'Review' : q.completion_status === 'in_progress' ? 'Continue' : 'Start'}
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Curriculum Modules Roadmap */}
      <div className="space-y-3">
        <h2 className="text-lg font-bold text-neutral-900">Course Modules Roadmap — Python for Data Analytics</h2>
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {(dash?.modules || []).map((m: any) => (
            <div key={m.id} className={`rounded-2xl border bg-white p-5 shadow-sm flex flex-col justify-between gap-4 ${m.is_accessible ? 'border-neutral-200 hover:border-orange-300' : 'border-neutral-200 opacity-75'}`}>
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="px-2 py-0.5 rounded-md bg-neutral-100 text-neutral-700 text-[11px] font-bold uppercase">
                    Stage {m.stage_number} • {m.library}
                  </span>
                  <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold capitalize ${MODULE_STATUS_BADGE[m.status] || 'bg-neutral-100'}`}>
                    {m.status.replace(/_/g, ' ')}
                  </span>
                </div>
                <h3 className="font-bold text-neutral-900">{m.title}</h3>
                <p className="text-xs text-neutral-600">{m.description}</p>
              </div>
              {m.is_accessible ? (
                <button
                  type="button"
                  onClick={() => openModule(m.id)}
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2 text-xs font-semibold"
                >
                  <Table2 className="w-3.5 h-3.5" /> Open Lessons &amp; Practice ({m.completed_questions}/{m.total_questions})
                </button>
              ) : (
                <div className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-neutral-100 text-neutral-500 px-4 py-2 text-xs font-semibold">
                  <Lock className="w-3.5 h-3.5" /> Locked by Instructor
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
