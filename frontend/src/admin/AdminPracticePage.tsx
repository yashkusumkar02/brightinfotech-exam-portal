import React, { useEffect, useState } from 'react';
import {
  BarChart3,
  CheckCircle2,
  Code2,
  Edit3,
  Eye,
  Filter,
  Globe,
  Layers,
  Lock,
  Plus,
  Search,
  Send,
  Sparkles,
  Trash2,
  Users,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import { Batch, Student } from '../types';

const PRACTICE_TOPICS = [
  'Variables',
  'Data Types',
  'Operators',
  'Conditional Statements',
  'Loops',
  'Nested Loops',
  'Functions',
  'Lists',
  'Tuples',
  'Sets',
  'Dictionaries',
  'Strings',
  'File Handling',
  'Other Python Topics',
];

interface PracticeQuestionSummary {
  id: string;
  title: string;
  language: string;
  topic: string;
  difficulty: 'easy' | 'medium' | 'hard';
  description: string;
  status: 'draft' | 'published';
  assign_all: boolean;
  batch_ids: string[];
  batch_names: string[];
  student_ids: string[];
  eligible_students: number;
  test_cases_count: number;
  hidden_test_cases_count: number;
  hints_count: number;
  submissions_count: number;
  completed_count: number;
  in_progress_count: number;
  created_at?: string | null;
}

interface PracticeAnalyticsData {
  summary: {
    total_assigned_questions: number;
    total_attempts: number;
    completed_questions: number;
    pending_questions: number;
  };
  student_activity: {
    student_id: string;
    full_name: string;
    student_code: string;
    batches: string[];
    total_submissions: number;
    accepted_submissions: number;
    completed_questions: number;
    hints_used: number;
  }[];
  batch_performance: {
    batch_id: string;
    batch_name: string;
    total_students: number;
    total_submissions: number;
    accepted_submissions: number;
    completed_questions: number;
    acceptance_rate_pct: number;
  }[];
  difficult_questions: {
    question_id: string;
    title: string;
    topic: string;
    difficulty: string;
    total_submissions: number;
    accepted_count: number;
    failed_count: number;
    pass_rate_pct: number;
  }[];
  frequently_failed_questions: {
    question_id: string;
    title: string;
    topic: string;
    failed_count: number;
    pass_rate_pct: number;
  }[];
  topic_performance: {
    topic: string;
    questions: number;
    submissions: number;
    accepted: number;
    acceptance_rate_pct: number;
  }[];
}

const LEARNING_STAGES = [
  {
    id: 'basics',
    label: 'Basics Only — Variables & Math (No if/else, no loops, no split)',
    beginnerSafe: true,
  },
  {
    id: 'conditions',
    label: 'Up to If / Elif / Else (Separate-line inputs, no loops or split)',
    beginnerSafe: true,
  },
  {
    id: 'loops',
    label: 'Up to Loops (for / while) — Beginner Standard (NO split / lists)',
    beginnerSafe: true,
  },
  {
    id: 'functions',
    label: 'Up to Functions (def) — Separate-line inputs (NO split / lists)',
    beginnerSafe: true,
  },
  {
    id: 'lists_strings',
    label: 'Up to Lists & Strings (.split() & indexing allowed)',
    beginnerSafe: false,
  },
  {
    id: 'full',
    label: 'Full Python (Lists, Tuples, Sets, Dictionaries & Files)',
    beginnerSafe: false,
  },
] as const;

const AI_QUICK_PRESETS = [
  { id: 'p_basics', label: 'Variables & Math', stage: 'basics', topic: 'Variables', difficulty: 'easy' as const },
  { id: 'p_cond', label: 'If / Else Decisions', stage: 'conditions', topic: 'Conditional Statements', difficulty: 'easy' as const },
  { id: 'p_loops', label: 'For / While Loops', stage: 'loops', topic: 'Loops', difficulty: 'easy' as const },
  { id: 'p_func', label: 'Functions (def)', stage: 'functions', topic: 'Functions', difficulty: 'easy' as const },
  { id: 'p_lists', label: 'Lists & split()', stage: 'lists_strings', topic: 'Lists', difficulty: 'medium' as const },
  { id: 'p_mixed', label: 'Mixed (Current Level)', stage: '', topic: 'Mixed', difficulty: 'easy' as const },
];

const emptyForm = () => ({
  title: '',
  language: 'python',
  topic: 'Variables',
  difficulty: 'easy' as 'easy' | 'medium' | 'hard',
  description: '',
  input_format: '',
  output_format: '',
  constraints: '',
  example_input: '',
  example_output: '',
  explanation: '',
  starter_code: '# Write your Python solution here\n',
  status: 'published' as 'draft' | 'published',
  assign_all: false,
  batch_ids: [] as string[],
  student_ids: [] as string[],
  hints: [{ hint_text: '' }],
  test_cases: [{ input_data: '', expected_output: '', is_hidden: false }],
});

export const AdminPracticePage: React.FC = () => {
  const { showToast } = useToast();
  const [activeTab, setActiveTab] = useState<'questions' | 'analytics'>('questions');
  const [questions, setQuestions] = useState<PracticeQuestionSummary[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [students, setStudents] = useState<Student[]>([]);
  const [aiProviders, setAiProviders] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const [showAiModal, setShowAiModal] = useState(false);
  const [aiGenerating, setAiGenerating] = useState(false);
  const [showAiAdvanced, setShowAiAdvanced] = useState(false);
  const [aiForm, setAiForm] = useState({
    count: 3,
    topic: 'Mixed',
    difficulty: 'easy' as 'easy' | 'medium' | 'hard' | 'mixed',
    learning_stage: 'loops' as 'basics' | 'conditions' | 'loops' | 'functions' | 'lists_strings' | 'full',
    instructions: '',
    provider_override: '',
    status: 'published' as 'draft' | 'published',
    assign_all: true,
    batch_ids: [] as string[],
    student_ids: [] as string[],
  });

  const [search, setSearch] = useState('');
  const [topicFilter, setTopicFilter] = useState('');
  const [diffFilter, setDiffFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const [showFormModal, setShowFormModal] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState(emptyForm());
  const [studentSearch, setStudentSearch] = useState('');
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<PracticeQuestionSummary | null>(null);

  const [submissionsModal, setSubmissionsModal] = useState<{
    question: PracticeQuestionSummary;
    submissions: any[];
  } | null>(null);
  const [selectedCodePreview, setSelectedCodePreview] = useState<string | null>(null);

  // Analytics state
  const [analytics, setAnalytics] = useState<PracticeAnalyticsData | null>(null);
  const [analyticsBatch, setAnalyticsBatch] = useState('');
  const [analyticsQuestion, setAnalyticsQuestion] = useState('');
  const [analyticsDateFrom, setAnalyticsDateFrom] = useState('');
  const [analyticsDateTo, setAnalyticsDateTo] = useState('');

  const loadQuestionsAndMeta = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (topicFilter) qs.set('topic', topicFilter);
      if (diffFilter) qs.set('difficulty', diffFilter);
      if (statusFilter) qs.set('status', statusFilter);
      if (search.trim()) qs.set('search', search.trim());

      const [qRows, bRows, sRows, pRows] = await Promise.all([
        apiRequest<PracticeQuestionSummary[]>(`/admin/practice/questions?${qs.toString()}`),
        apiRequest<Batch[]>('/admin/batches').catch(() => []),
        apiRequest<Student[]>('/admin/students').catch(() => []),
        apiRequest<any[]>('/admin/ai-providers').catch(() => []),
      ]);
      setQuestions(Array.isArray(qRows) ? qRows : []);
      setBatches(Array.isArray(bRows) ? bRows : []);
      setStudents(Array.isArray(sRows) ? sRows : []);
      setAiProviders(Array.isArray(pRows) ? pRows : []);
    } catch (err: any) {
      showToast(err.message || 'Failed to load practice questions', 'error');
    } finally {
      setLoading(false);
    }
  };

  const loadAnalytics = async () => {
    try {
      const qs = new URLSearchParams();
      if (analyticsBatch) qs.set('batch_id', analyticsBatch);
      if (analyticsQuestion) qs.set('question_id', analyticsQuestion);
      if (analyticsDateFrom) qs.set('date_from', analyticsDateFrom);
      if (analyticsDateTo) qs.set('date_to', analyticsDateTo);
      const res = await apiRequest<PracticeAnalyticsData>(`/admin/practice/analytics?${qs.toString()}`);
      setAnalytics(res);
    } catch (err: any) {
      showToast(err.message || 'Failed to load practice analytics', 'error');
    }
  };

  useEffect(() => {
    loadQuestionsAndMeta();
  }, [topicFilter, diffFilter, statusFilter]);

  useEffect(() => {
    if (activeTab === 'analytics') {
      loadAnalytics();
    }
  }, [activeTab, analyticsBatch, analyticsQuestion, analyticsDateFrom, analyticsDateTo]);

  const openCreateModal = () => {
    setEditingId(null);
    setForm(emptyForm());
    setShowFormModal(true);
  };

  const openEditModal = async (q: PracticeQuestionSummary) => {
    try {
      const detail = await apiRequest<any>(`/admin/practice/questions/${q.id}`);
      setEditingId(q.id);
      setForm({
        title: detail.title || '',
        language: detail.language || 'python',
        topic: detail.topic || 'Variables',
        difficulty: detail.difficulty || 'easy',
        description: detail.description || '',
        input_format: detail.input_format || '',
        output_format: detail.output_format || '',
        constraints: detail.constraints || '',
        example_input: detail.example_input || '',
        example_output: detail.example_output || '',
        explanation: detail.explanation || '',
        starter_code: detail.starter_code || '# Write your Python solution here\n',
        status: detail.status || 'draft',
        assign_all: Boolean(detail.assign_all),
        batch_ids: detail.batch_ids || [],
        student_ids: detail.student_ids || [],
        hints:
          detail.hints && detail.hints.length > 0
            ? detail.hints.map((h: any) => ({ hint_text: h.hint_text }))
            : [{ hint_text: '' }],
        test_cases:
          detail.test_cases && detail.test_cases.length > 0
            ? detail.test_cases.map((tc: any) => ({
                input_data: tc.input_data || '',
                expected_output: tc.expected_output || '',
                is_hidden: Boolean(tc.is_hidden),
              }))
            : [{ input_data: '', expected_output: '', is_hidden: false }],
      });
      setShowFormModal(true);
    } catch (err: any) {
      showToast(err.message || 'Failed to load question details', 'error');
    }
  };

  const handleSave = async (targetStatus: 'draft' | 'published') => {
    if (!form.title.trim() || !form.description.trim()) {
      showToast('Question title and problem description are required.', 'error');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        ...form,
        status: targetStatus,
        hints: form.hints.filter((h) => h.hint_text.trim()),
        test_cases: form.test_cases.filter((tc) => tc.input_data !== '' || tc.expected_output !== ''),
      };
      if (editingId) {
        await apiRequest(`/admin/practice/questions/${editingId}`, {
          method: 'PUT',
          body: JSON.stringify(payload),
        });
        showToast('Practice question updated.', 'success');
      } else {
        await apiRequest('/admin/practice/questions', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast(
          targetStatus === 'published' ? 'Practice question published to assigned students.' : 'Practice question saved as draft.',
          'success',
        );
      }
      setShowFormModal(false);
      loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Failed to save question', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleTogglePublish = async (q: PracticeQuestionSummary) => {
    const action = q.status === 'published' ? 'unpublish' : 'publish';
    try {
      await apiRequest(`/admin/practice/questions/${q.id}/${action}`, { method: 'POST' });
      showToast(action === 'publish' ? 'Question published.' : 'Question moved to Draft.', 'success');
      loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Status update failed', 'error');
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await apiRequest(`/admin/practice/questions/${deleteTarget.id}`, { method: 'DELETE' });
      showToast('Practice question deleted.', 'success');
      setDeleteTarget(null);
      loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Delete failed', 'error');
    }
  };

  const openSubmissions = async (q: PracticeQuestionSummary) => {
    try {
      const res = await apiRequest<any>(`/admin/practice/questions/${q.id}/submissions`);
      setSubmissionsModal(res);
      setSelectedCodePreview(null);
    } catch (err: any) {
      showToast(err.message || 'Failed to load submissions', 'error');
    }
  };

  const activeStudentsList = students.filter((st) => st.is_active);

  const toggleBatch = (bid: string, checked?: boolean) => {
    setForm((f) => {
      const nextChecked = checked !== undefined ? checked : !f.batch_ids.includes(bid);
      const batchStudentIds = activeStudentsList
        .filter((s) => (s.batches || []).some((b) => b.id === bid))
        .map((s) => s.id);
      if (nextChecked) {
        const nextBatches = Array.from(new Set([...f.batch_ids, bid]));
        const nextStudents = Array.from(new Set([...f.student_ids, ...batchStudentIds]));
        return { ...f, batch_ids: nextBatches, student_ids: nextStudents };
      } else {
        const nextBatches = f.batch_ids.filter((id) => id !== bid);
        const stillInOtherBatch = new Set(
          activeStudentsList
            .filter((s) => (s.batches || []).some((b) => nextBatches.includes(b.id)))
            .map((s) => s.id),
        );
        const nextStudents = f.student_ids.filter(
          (id) => !batchStudentIds.includes(id) || stillInOtherBatch.has(id),
        );
        return { ...f, batch_ids: nextBatches, student_ids: nextStudents };
      }
    });
  };

  const selectAllInSelectedBatches = () => {
    setForm((f) => {
      const inBatches = activeStudentsList
        .filter((s) => (s.batches || []).some((b) => f.batch_ids.includes(b.id)))
        .map((s) => s.id);
      return { ...f, student_ids: Array.from(new Set([...f.student_ids, ...inBatches])) };
    });
  };

  const toggleStudent = (sid: string) => {
    setForm((f) => ({
      ...f,
      student_ids: f.student_ids.includes(sid) ? f.student_ids.filter((id) => id !== sid) : [...f.student_ids, sid],
    }));
  };

  const toggleAiBatch = (bid: string, checked?: boolean) => {
    setAiForm((f) => {
      const nextChecked = checked !== undefined ? checked : !f.batch_ids.includes(bid);
      const batchStudentIds = activeStudentsList
        .filter((s) => (s.batches || []).some((b) => b.id === bid))
        .map((s) => s.id);
      if (nextChecked) {
        return {
          ...f,
          batch_ids: Array.from(new Set([...f.batch_ids, bid])),
          student_ids: Array.from(new Set([...f.student_ids, ...batchStudentIds])),
        };
      }
      const nextBatches = f.batch_ids.filter((id) => id !== bid);
      const stillInOtherBatch = new Set(
        activeStudentsList
          .filter((s) => (s.batches || []).some((b) => nextBatches.includes(b.id)))
          .map((s) => s.id),
      );
      return {
        ...f,
        batch_ids: nextBatches,
        student_ids: f.student_ids.filter((id) => !batchStudentIds.includes(id) || stillInOtherBatch.has(id)),
      };
    });
  };

  const handleAiGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!aiForm.assign_all && aiForm.batch_ids.length === 0 && aiForm.student_ids.length === 0) {
      showToast('Select "All Active Students" or pick at least one batch/student.', 'error');
      return;
    }
    setAiGenerating(true);
    try {
      const res = await apiRequest<any>('/admin/practice/questions/ai-generate', {
        method: 'POST',
        body: JSON.stringify({
          count: Math.max(1, Math.min(15, Number(aiForm.count) || 3)),
          topic: aiForm.topic,
          difficulty: aiForm.difficulty,
          learning_stage: aiForm.learning_stage,
          instructions: aiForm.instructions,
          provider_override: aiForm.provider_override || null,
          status: aiForm.status,
          assign_all: aiForm.assign_all,
          batch_ids: aiForm.assign_all ? [] : aiForm.batch_ids,
          student_ids: aiForm.assign_all ? [] : aiForm.student_ids,
        }),
      });
      showToast(
        `Generated ${res.generated_count}/${res.requested_count} verified practice question(s) via ${res.provider_used} (${res.model_used}).`,
        'success',
      );
      setShowAiModal(false);
      await loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'AI practice question generation failed.', 'error');
    } finally {
      setAiGenerating(false);
    }
  };

  const activeStudentsInSelectedBatchesCount = activeStudentsList.filter((s) =>
    (s.batches || []).some((b) => form.batch_ids.includes(b.id)),
  ).length;
  const totalEligibleActiveCount = form.assign_all
    ? activeStudentsList.length
    : Array.from(
        new Set([
          ...form.student_ids.filter((id) => activeStudentsList.some((s) => s.id === id)),
          ...activeStudentsList
            .filter((s) => (s.batches || []).some((b) => form.batch_ids.includes(b.id)))
            .map((s) => s.id),
        ]),
      ).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-orange-600">
            <Code2 className="w-3.5 h-3.5" /> DRISHTI Practice Arena
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">Practice Management</h1>
          <p className="text-sm text-neutral-500">
            Create, assign, and publish independent Python coding practice questions and review student progress.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl bg-neutral-100 p-1 border border-neutral-200">
            <button
              type="button"
              onClick={() => setActiveTab('questions')}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                activeTab === 'questions' ? 'bg-orange-600 text-white shadow-sm' : 'text-neutral-700'
              }`}
            >
              Questions ({questions.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('analytics')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                activeTab === 'analytics' ? 'bg-neutral-900 text-white shadow-sm' : 'text-neutral-700'
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5" /> Practice Analytics
            </button>
          </div>

          <button
            type="button"
            onClick={() => setShowAiModal(true)}
            className="inline-flex items-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-4 py-2 text-sm font-semibold shadow-sm"
          >
            <Sparkles className="w-4 h-4 text-orange-400" /> AI Generate Questions
          </button>

          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2 text-sm font-semibold shadow-sm"
          >
            <Plus className="w-4 h-4" /> Create Practice Question
          </button>
        </div>
      </div>

      {activeTab === 'questions' ? (
        <>
          {/* Filters */}
          <div className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-neutral-400 absolute left-3.5 top-3" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && loadQuestionsAndMeta()}
                placeholder="Search practice questions by title or topic..."
                className="w-full rounded-xl border border-neutral-200 bg-white pl-10 pr-4 py-2 text-sm outline-none focus:border-orange-500"
              />
            </div>
            <select
              value={topicFilter}
              onChange={(e) => setTopicFilter(e.target.value)}
              className="rounded-xl border border-neutral-200 bg-white px-3 py-2 text-sm outline-none"
            >
              <option value="">All Topics</option>
              {PRACTICE_TOPICS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <select
              value={diffFilter}
              onChange={(e) => setDiffFilter(e.target.value)}
              className="rounded-xl border border-neutral-200 bg-white px-3 py-2 text-sm outline-none"
            >
              <option value="">All Difficulties</option>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-neutral-200 bg-white px-3 py-2 text-sm outline-none"
            >
              <option value="">All Status</option>
              <option value="published">Published</option>
              <option value="draft">Draft</option>
            </select>
          </div>

          {loading ? (
            <LoadingSpinner label="Loading Practice Questions..." />
          ) : questions.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-12 text-center text-sm text-neutral-500 space-y-3">
              <p>
                No practice questions yet. Generate verified Python questions automatically with AI or create one manually.
              </p>
              <button
                type="button"
                onClick={() => setShowAiModal(true)}
                className="inline-flex items-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-4 py-2 text-xs font-semibold shadow-sm"
              >
                <Sparkles className="w-3.5 h-3.5 text-orange-400" /> Open AI Question Generator
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              {questions.map((q) => (
                <div
                  key={q.id}
                  className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4 hover:border-orange-300 transition"
                >
                  <div className="space-y-2 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase ${
                          q.status === 'published' ? 'bg-emerald-100 text-emerald-700' : 'bg-neutral-200 text-neutral-700'
                        }`}
                      >
                        {q.status}
                      </span>
                      <span className="px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 text-xs font-semibold">
                        {q.topic}
                      </span>
                      <span className="px-2.5 py-0.5 rounded-full bg-neutral-100 text-neutral-700 text-xs font-semibold capitalize">
                        {q.difficulty}
                      </span>
                      <span className="text-xs text-neutral-500">
                        {q.test_cases_count} tests ({q.hidden_test_cases_count} hidden) • {q.hints_count} hints
                      </span>
                    </div>

                    <h2 className="text-base font-bold text-neutral-900">{q.title}</h2>
                    <p className="text-xs text-neutral-600 line-clamp-2">{q.description}</p>

                    <div className="flex flex-wrap items-center gap-3 text-xs text-neutral-500 pt-1">
                      <span className="inline-flex items-center gap-1">
                        {q.assign_all ? <Globe className="w-3.5 h-3.5 text-orange-600" /> : <Users className="w-3.5 h-3.5 text-orange-600" />}
                        {q.assign_all
                          ? 'Assigned to All Students'
                          : q.batch_names.length > 0
                          ? `Batches: ${q.batch_names.join(', ')}`
                          : q.student_ids.length > 0
                          ? `${q.student_ids.length} selected student(s)`
                          : 'Unassigned'}
                      </span>
                      <span>• {q.eligible_students} eligible</span>
                      <span>• {q.submissions_count} submissions</span>
                      <span className="text-emerald-700 font-semibold">• {q.completed_count} completed</span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => openSubmissions(q)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-200 hover:bg-neutral-50 px-3 py-1.5 text-xs font-semibold text-neutral-700"
                    >
                      <Eye className="w-3.5 h-3.5" /> Submissions ({q.submissions_count})
                    </button>
                    <button
                      type="button"
                      onClick={() => handleTogglePublish(q)}
                      className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold ${
                        q.status === 'published'
                          ? 'border border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100'
                          : 'bg-emerald-600 hover:bg-emerald-700 text-white'
                      }`}
                    >
                      <Send className="w-3.5 h-3.5" />
                      {q.status === 'published' ? 'Unpublish' : 'Publish'}
                    </button>
                    <button
                      type="button"
                      onClick={() => openEditModal(q)}
                      title="Edit Question"
                      className="p-2 rounded-lg hover:bg-orange-50 text-orange-600"
                    >
                      <Edit3 className="w-4 h-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleteTarget(q)}
                      title="Delete Question"
                      className="p-2 rounded-lg hover:bg-rose-50 text-rose-600"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        /* ADMIN PRACTICE ANALYTICS TAB */
        <div className="space-y-6">
          <div className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase text-neutral-500">
              <Filter className="w-3.5 h-3.5 text-orange-600" /> Filters:
            </span>
            <select
              value={analyticsBatch}
              onChange={(e) => setAnalyticsBatch(e.target.value)}
              className="rounded-xl border border-neutral-200 px-3 py-1.5 text-xs"
            >
              <option value="">All Batches</option>
              {batches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
            <select
              value={analyticsQuestion}
              onChange={(e) => setAnalyticsQuestion(e.target.value)}
              className="rounded-xl border border-neutral-200 px-3 py-1.5 text-xs"
            >
              <option value="">All Questions</option>
              {questions.map((q) => (
                <option key={q.id} value={q.id}>
                  {q.title}
                </option>
              ))}
            </select>
            <input
              type="date"
              value={analyticsDateFrom}
              onChange={(e) => setAnalyticsDateFrom(e.target.value)}
              className="rounded-xl border border-neutral-200 px-3 py-1.5 text-xs"
              aria-label="Date from"
            />
            <input
              type="date"
              value={analyticsDateTo}
              onChange={(e) => setAnalyticsDateTo(e.target.value)}
              className="rounded-xl border border-neutral-200 px-3 py-1.5 text-xs"
              aria-label="Date to"
            />
          </div>

          {!analytics ? (
            <LoadingSpinner label="Loading Practice Analytics..." />
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
                  <div className="text-xs font-medium text-neutral-500">Assigned Questions</div>
                  <div className="text-2xl font-bold text-neutral-900 mt-1">{analytics.summary.total_assigned_questions}</div>
                </div>
                <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
                  <div className="text-xs font-medium text-neutral-500">Total Submissions / Attempts</div>
                  <div className="text-2xl font-bold text-orange-600 mt-1">{analytics.summary.total_attempts}</div>
                </div>
                <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
                  <div className="text-xs font-medium text-neutral-500">Completed Student Solutions</div>
                  <div className="text-2xl font-bold text-emerald-600 mt-1">{analytics.summary.completed_questions}</div>
                </div>
                <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm">
                  <div className="text-xs font-medium text-neutral-500">Pending Student Slots</div>
                  <div className="text-2xl font-bold text-neutral-900 mt-1">{analytics.summary.pending_questions}</div>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-3">
                  <h2 className="text-base font-bold text-neutral-900">Topic-Wise Performance</h2>
                  {analytics.topic_performance.length === 0 ? (
                    <p className="text-xs text-neutral-500">No topic data recorded yet.</p>
                  ) : (
                    <div className="space-y-2.5">
                      {analytics.topic_performance.map((tp) => (
                        <div key={tp.topic} className="space-y-1">
                          <div className="flex justify-between text-xs font-semibold">
                            <span>{tp.topic} ({tp.questions} Qs)</span>
                            <span className="text-orange-600">
                              {tp.acceptance_rate_pct}% pass ({tp.accepted}/{tp.submissions})
                            </span>
                          </div>
                          <div className="h-2 rounded-full bg-neutral-100 overflow-hidden">
                            <div className="h-full bg-orange-600 rounded-full" style={{ width: `${Math.max(4, tp.acceptance_rate_pct)}%` }} />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-3">
                  <h2 className="text-base font-bold text-neutral-900">Frequently Failed &amp; Difficult Questions</h2>
                  {analytics.frequently_failed_questions.length === 0 ? (
                    <p className="text-xs text-neutral-500">No failed submissions recorded yet.</p>
                  ) : (
                    <div className="divide-y divide-neutral-100">
                      {analytics.frequently_failed_questions.map((fq) => (
                        <div key={fq.question_id} className="py-2 flex items-center justify-between text-xs">
                          <div>
                            <div className="font-bold text-neutral-900">{fq.title}</div>
                            <div className="text-neutral-500">{fq.topic}</div>
                          </div>
                          <span className="px-2.5 py-0.5 rounded-full bg-rose-50 text-rose-700 font-semibold">
                            {fq.failed_count} failed ({fq.pass_rate_pct}% pass)
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-3">
                  <h2 className="text-base font-bold text-neutral-900 flex items-center gap-2">
                    <Layers className="w-4 h-4 text-orange-600" /> Batch-Wise Practice Performance
                  </h2>
                  <div className="divide-y divide-neutral-100">
                    {analytics.batch_performance.map((b) => (
                      <div key={b.batch_id} className="py-2.5 flex items-center justify-between text-xs">
                        <div>
                          <div className="font-bold text-neutral-900">{b.batch_name}</div>
                          <div className="text-neutral-500">{b.total_students} students • {b.completed_questions} completions</div>
                        </div>
                        <span className="px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 font-semibold">
                          {b.acceptance_rate_pct}% accepted ({b.total_submissions} subs)
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-3">
                  <h2 className="text-base font-bold text-neutral-900">Student-Wise Practice Activity</h2>
                  {analytics.student_activity.length === 0 ? (
                    <p className="text-xs text-neutral-500">No student practice attempts yet.</p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-neutral-50 uppercase text-neutral-500">
                          <tr>
                            <th className="p-2">Student</th>
                            <th className="p-2">Completed</th>
                            <th className="p-2">Accepted / Total</th>
                            <th className="p-2">Hints</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-neutral-100">
                          {analytics.student_activity.map((st) => (
                            <tr key={st.student_id}>
                              <td className="p-2">
                                <div className="font-semibold text-neutral-900">{st.full_name}</div>
                                <div className="font-mono text-orange-600">{st.student_code}</div>
                              </td>
                              <td className="p-2 font-bold text-emerald-700">{st.completed_questions}</td>
                              <td className="p-2">
                                {st.accepted_submissions} / {st.total_submissions}
                              </td>
                              <td className="p-2">{st.hints_used}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* CREATE / EDIT PRACTICE QUESTION MODAL */}
      <Modal
        open={showFormModal}
        onClose={() => setShowFormModal(false)}
        title={editingId ? 'Edit Practice Question' : 'Create Practice Question'}
        size="2xl"
        footer={
          <>
            <button type="button" onClick={() => setShowFormModal(false)} className="px-4 py-2 rounded-xl border border-neutral-300 text-sm">
              Cancel
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => handleSave('draft')}
              className="px-4 py-2 rounded-xl border border-neutral-300 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 text-sm font-semibold"
            >
              Save as Draft
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => handleSave('published')}
              className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold"
            >
              {saving ? 'Saving...' : 'Save & Publish'}
            </button>
          </>
        }
      >
        {!editingId && (
          <div className="rounded-xl border border-orange-200 bg-orange-50/70 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs text-neutral-800">
              <span className="font-bold text-orange-700">Want AI to create questions automatically?</span>{' '}
              Generate 1–15 sandbox-verified Python challenges using your Exam AI models.
            </div>
            <button
              type="button"
              onClick={() => {
                setShowFormModal(false);
                setShowAiModal(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-neutral-900 hover:bg-neutral-800 text-white px-3 py-1.5 text-xs font-semibold shrink-0"
            >
              <Sparkles className="w-3.5 h-3.5 text-orange-400" /> Switch to AI Generator
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium mb-1">Question Title *</label>
            <input
              required
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="e.g. Check Even or Odd Number"
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Programming Language</label>
            <select
              value={form.language}
              onChange={(e) => setForm({ ...form, language: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            >
              <option value="python">Python 3</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Topic *</label>
            <select
              value={form.topic}
              onChange={(e) => setForm({ ...form, topic: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            >
              {PRACTICE_TOPICS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Difficulty Level</label>
            <select
              value={form.difficulty}
              onChange={(e) => setForm({ ...form, difficulty: e.target.value as any })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            >
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium mb-1">Publishing Status</label>
            <select
              value={form.status}
              onChange={(e) => setForm({ ...form, status: e.target.value as any })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            >
              <option value="published">Published (Visible to Assigned Students)</option>
              <option value="draft">Draft (Hidden from Students)</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1">Problem Description *</label>
          <textarea
            rows={3}
            required
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="Write a clear beginner-friendly problem statement..."
            className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium mb-1">Input Format</label>
            <textarea
              rows={2}
              value={form.input_format}
              onChange={(e) => setForm({ ...form, input_format: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Output Format</label>
            <textarea
              rows={2}
              value={form.output_format}
              onChange={(e) => setForm({ ...form, output_format: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Example Input</label>
            <textarea
              rows={2}
              value={form.example_input}
              onChange={(e) => setForm({ ...form, example_input: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Example Output</label>
            <textarea
              rows={2}
              value={form.example_output}
              onChange={(e) => setForm({ ...form, example_output: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm font-mono"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium mb-1">Constraints</label>
            <input
              value={form.constraints}
              onChange={(e) => setForm({ ...form, constraints: e.target.value })}
              placeholder="e.g. 1 <= n <= 10^5"
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Explanation</label>
            <input
              value={form.explanation}
              onChange={(e) => setForm({ ...form, explanation: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1">Starter Code</label>
          <textarea
            rows={3}
            value={form.starter_code}
            onChange={(e) => setForm({ ...form, starter_code: e.target.value })}
            className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-xs font-mono"
          />
        </div>

        {/* Progressive Hints */}
        <div className="space-y-2 border border-neutral-200 rounded-xl p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase text-neutral-600">Progressive Hints</span>
            <button
              type="button"
              onClick={() => setForm({ ...form, hints: [...form.hints, { hint_text: '' }] })}
              className="text-xs font-semibold text-orange-600 hover:text-orange-700"
            >
              + Add Hint
            </button>
          </div>
          {form.hints.map((h, idx) => (
            <div key={idx} className="flex gap-2">
              <input
                value={h.hint_text}
                onChange={(e) => {
                  const next = [...form.hints];
                  next[idx] = { hint_text: e.target.value };
                  setForm({ ...form, hints: next });
                }}
                placeholder={`Hint ${idx + 1}...`}
                className="flex-1 rounded-lg border border-neutral-300 px-3 py-1.5 text-xs"
              />
              {form.hints.length > 1 && (
                <button
                  type="button"
                  onClick={() => setForm({ ...form, hints: form.hints.filter((_, i) => i !== idx) })}
                  className="text-xs text-rose-600 px-2"
                >
                  Remove
                </button>
              )}
            </div>
          ))}
        </div>

        {/* Test Cases */}
        <div className="space-y-2 border border-neutral-200 rounded-xl p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase text-neutral-600">Test Cases (Public &amp; Hidden)</span>
            <button
              type="button"
              onClick={() =>
                setForm({
                  ...form,
                  test_cases: [...form.test_cases, { input_data: '', expected_output: '', is_hidden: false }],
                })
              }
              className="text-xs font-semibold text-orange-600 hover:text-orange-700"
            >
              + Add Test Case
            </button>
          </div>
          {form.test_cases.map((tc, idx) => (
            <div key={idx} className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-start bg-neutral-50 p-2 rounded-lg">
              <textarea
                rows={2}
                placeholder={`Test #${idx + 1} Input`}
                value={tc.input_data}
                onChange={(e) => {
                  const next = [...form.test_cases];
                  next[idx] = { ...next[idx], input_data: e.target.value };
                  setForm({ ...form, test_cases: next });
                }}
                className="sm:col-span-5 rounded-lg border border-neutral-300 bg-white px-2.5 py-1.5 text-xs font-mono"
              />
              <textarea
                rows={2}
                placeholder={`Test #${idx + 1} Expected Output`}
                value={tc.expected_output}
                onChange={(e) => {
                  const next = [...form.test_cases];
                  next[idx] = { ...next[idx], expected_output: e.target.value };
                  setForm({ ...form, test_cases: next });
                }}
                className="sm:col-span-5 rounded-lg border border-neutral-300 bg-white px-2.5 py-1.5 text-xs font-mono"
              />
              <div className="sm:col-span-2 flex flex-col gap-1.5">
                <label className="inline-flex items-center gap-1.5 text-[11px] font-semibold cursor-pointer">
                  <input
                    type="checkbox"
                    checked={tc.is_hidden}
                    onChange={(e) => {
                      const next = [...form.test_cases];
                      next[idx] = { ...next[idx], is_hidden: e.target.checked };
                      setForm({ ...form, test_cases: next });
                    }}
                  />
                  <Lock className="w-3 h-3 text-orange-600" /> Hidden
                </label>
                {form.test_cases.length > 1 && (
                  <button
                    type="button"
                    onClick={() => setForm({ ...form, test_cases: form.test_cases.filter((_, i) => i !== idx) })}
                    className="text-[11px] text-rose-600 text-left"
                  >
                    Remove
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>

        {/* Strict Active Student & Multi-Batch Assignment (Matches Exam Assignment UX) */}
        <div className="space-y-3 border border-neutral-200 rounded-xl p-3.5 bg-neutral-50/70">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-xs font-bold uppercase text-neutral-700 block">
                Assign Active Students &amp; Batches
              </span>
              <span className="text-[11px] text-neutral-500">
                Only active assigned students can access published practice questions.
              </span>
            </div>
            {!form.assign_all && (
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  disabled={form.batch_ids.length === 0}
                  onClick={selectAllInSelectedBatches}
                  className="rounded-lg bg-orange-50 text-orange-700 hover:bg-orange-100 disabled:opacity-40 px-2.5 py-1 text-[11px] font-semibold"
                >
                  Select All in Selected Batches
                </button>
                <button
                  type="button"
                  onClick={() => setForm((f) => ({ ...f, batch_ids: [], student_ids: [] }))}
                  className="rounded-lg border border-neutral-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-neutral-600"
                >
                  Clear Selection
                </button>
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px]">
            <div className="rounded-lg bg-white border border-neutral-200 p-2">
              <div className="text-neutral-500">Active Students (System)</div>
              <div className="text-sm font-bold text-emerald-700">{activeStudentsList.length}</div>
            </div>
            <div className="rounded-lg bg-white border border-neutral-200 p-2">
              <div className="text-neutral-500">Active in Selected Batches</div>
              <div className="text-sm font-bold text-neutral-900">{activeStudentsInSelectedBatchesCount}</div>
            </div>
            <div className="rounded-lg bg-white border border-orange-200 p-2 col-span-2 sm:col-span-1">
              <div className="text-orange-700 font-medium">Total Eligible Active</div>
              <div className="text-sm font-bold text-orange-600">{totalEligibleActiveCount}</div>
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs font-semibold text-neutral-800 cursor-pointer bg-white border border-neutral-200 rounded-lg px-3 py-2">
            <input
              type="checkbox"
              checked={form.assign_all}
              onChange={(e) => setForm({ ...form, assign_all: e.target.checked })}
            />
            Assign to All Active Students ({activeStudentsList.length})
          </label>

          {!form.assign_all && (
            <div className="space-y-3 pt-1">
              <div>
                <div className="text-[11px] font-semibold text-neutral-600 mb-1.5">Select Batch(es)</div>
                <div className="flex flex-wrap gap-2">
                  {batches.map((b) => {
                    const checked = form.batch_ids.includes(b.id);
                    const batchActiveCount = activeStudentsList.filter((s) =>
                      (s.batches || []).some((sb) => sb.id === b.id),
                    ).length;
                    return (
                      <label
                        key={b.id}
                        className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs cursor-pointer transition ${
                          checked
                            ? 'border-orange-500 bg-orange-50 text-orange-800 font-semibold'
                            : 'border-neutral-200 bg-white text-neutral-700'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => toggleBatch(b.id, e.target.checked)}
                        />
                        <span>
                          {b.name} ({batchActiveCount} active)
                        </span>
                      </label>
                    );
                  })}
                  {batches.length === 0 && <span className="text-xs text-neutral-400">No batches created yet.</span>}
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-[11px] font-semibold text-neutral-600">
                    Individual Active Students ({form.student_ids.length} selected)
                  </label>
                  <input
                    type="text"
                    value={studentSearch}
                    onChange={(e) => setStudentSearch(e.target.value)}
                    placeholder="Filter active students by name, code..."
                    className="rounded-lg border border-neutral-200 bg-white px-2.5 py-1 text-xs w-full sm:w-56"
                  />
                </div>
                <div className="rounded-xl border border-neutral-200 bg-white p-2.5 max-h-40 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-xs">
                  {activeStudentsList
                    .filter((st) => {
                      const q = studentSearch.trim().toLowerCase();
                      if (!q) return true;
                      return (
                        st.full_name.toLowerCase().includes(q) ||
                        st.student_code.toLowerCase().includes(q) ||
                        st.email.toLowerCase().includes(q)
                      );
                    })
                    .map((st) => (
                      <label
                        key={st.id}
                        className="flex items-center justify-between gap-2 cursor-pointer hover:bg-orange-50/60 px-2 py-1 rounded-lg border border-transparent hover:border-orange-200"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <input
                            type="checkbox"
                            checked={form.student_ids.includes(st.id)}
                            onChange={() => toggleStudent(st.id)}
                          />
                          <div className="min-w-0">
                            <div className="font-medium text-neutral-900 truncate">{st.full_name}</div>
                            <div className="text-[10px] font-mono text-orange-600">{st.student_code}</div>
                          </div>
                        </div>
                        <span className="shrink-0 px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[10px] font-semibold">
                          Active
                        </span>
                      </label>
                    ))}
                  {activeStudentsList.length === 0 && (
                    <span className="text-xs text-neutral-400 col-span-2">No active students found.</span>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </Modal>

      {/* SUBMISSIONS VIEWER MODAL */}
      <Modal
        open={Boolean(submissionsModal)}
        onClose={() => setSubmissionsModal(null)}
        title={submissionsModal ? `Submissions — ${submissionsModal.question.title}` : ''}
        size="2xl"
        footer={
          <button type="button" onClick={() => setSubmissionsModal(null)} className="px-4 py-2 rounded-xl bg-neutral-900 text-white text-sm font-semibold">
            Close
          </button>
        }
      >
        {submissionsModal && (
          <div className="space-y-4">
            {submissionsModal.submissions.length === 0 ? (
              <p className="text-sm text-neutral-500 py-6 text-center">No student submissions yet for this question.</p>
            ) : (
              <div className="overflow-x-auto border border-neutral-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-neutral-50 uppercase text-neutral-500">
                    <tr>
                      <th className="p-2.5">Student</th>
                      <th className="p-2.5">Status</th>
                      <th className="p-2.5">Tests</th>
                      <th className="p-2.5">Attempts / Hints</th>
                      <th className="p-2.5">Code</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-neutral-100">
                    {submissionsModal.submissions.map((sub) => (
                      <tr key={sub.submission_id}>
                        <td className="p-2.5">
                          <div className="font-semibold">{sub.student_name}</div>
                          <div className="font-mono text-orange-600">{sub.student_code}</div>
                        </td>
                        <td className="p-2.5">
                          <span
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-semibold ${
                              sub.submission_status === 'Accepted'
                                ? 'bg-emerald-100 text-emerald-700'
                                : 'bg-rose-100 text-rose-700'
                            }`}
                          >
                            {sub.submission_status === 'Accepted' && <CheckCircle2 className="w-3 h-3" />}
                            {sub.submission_status}
                          </span>
                        </td>
                        <td className="p-2.5 font-mono">
                          {sub.passed_test_cases} / {sub.total_test_cases}
                        </td>
                        <td className="p-2.5">
                          {sub.attempts_count} attempts • {sub.hints_revealed} hints
                        </td>
                        <td className="p-2.5">
                          <button
                            type="button"
                            onClick={() => setSelectedCodePreview(sub.submitted_code)}
                            className="text-orange-600 font-semibold hover:underline"
                          >
                            View Code
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {selectedCodePreview !== null && (
              <div>
                <div className="text-xs font-bold text-neutral-600 mb-1">Submitted Python Code</div>
                <pre className="rounded-xl bg-neutral-900 text-emerald-300 p-3 text-xs font-mono overflow-x-auto max-h-60">
                  {selectedCodePreview}
                </pre>
              </div>
            )}
          </div>
        )}
      </Modal>

      <Modal
        open={showAiModal}
        onClose={() => !aiGenerating && setShowAiModal(false)}
        title="AI Generate Practice Questions"
        subtitle="Pick what students have learned so far — AI generates & sandbox-verifies ready-to-solve questions."
        size="xl"
        onSubmit={handleAiGenerate}
        footer={
          <>
            <button
              type="button"
              disabled={aiGenerating}
              onClick={() => setShowAiModal(false)}
              className="px-4 py-2 rounded-xl border border-neutral-300 text-sm disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={aiGenerating}
              className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold disabled:opacity-60"
            >
              <Sparkles className="w-4 h-4" />
              {aiGenerating ? 'Generating & Verifying Test Cases...' : `Generate ${aiForm.count} Question(s)`}
            </button>
          </>
        }
      >
        {(() => {
          const enabledProviders = aiProviders.filter((p) => p.is_enabled && p.api_key_present);
          const primaryProv = enabledProviders.find((p) => p.role === 'primary') || enabledProviders[0];
          const activeStageMeta = LEARNING_STAGES.find((st) => st.id === aiForm.learning_stage);
          return (
            <div className="space-y-4">
              <div
                className={`rounded-xl border px-3.5 py-2.5 text-xs flex flex-wrap items-center justify-between gap-2 ${
                  enabledProviders.length > 0
                    ? 'bg-orange-50/70 border-orange-200 text-neutral-800'
                    : 'bg-rose-50 border-rose-200 text-rose-800'
                }`}
              >
                <div>
                  {enabledProviders.length > 0 ? (
                    <>
                      <span className="font-bold text-orange-700">Active AI Engine:</span>{' '}
                      {primaryProv?.display_name || primaryProv?.provider} (
                      <span className="font-mono">{primaryProv?.model_name}</span>)
                      {enabledProviders.length > 1 && ` + ${enabledProviders.length - 1} failover provider(s)`}
                    </>
                  ) : (
                    <span>
                      No enabled AI provider found. Configure an API key in{' '}
                      <strong>System Settings → AI Providers</strong> first.
                    </span>
                  )}
                </div>
                <span className="text-[11px] font-semibold text-neutral-500">Shared with Exam AI Engine</span>
              </div>

              {/* Step 1: 1-Click Presets */}
              <div className="space-y-1.5">
                <div className="text-xs font-bold uppercase tracking-wider text-neutral-600">
                  1. Quick Presets (Click One to Auto-Fill)
                </div>
                <div className="flex flex-wrap gap-2">
                  {AI_QUICK_PRESETS.map((preset) => {
                    const selected =
                      (preset.stage ? aiForm.learning_stage === preset.stage : true) &&
                      aiForm.topic === preset.topic &&
                      aiForm.difficulty === preset.difficulty;
                    return (
                      <button
                        key={preset.id}
                        type="button"
                        onClick={() =>
                          setAiForm((f) => ({
                            ...f,
                            learning_stage: (preset.stage || f.learning_stage) as any,
                            topic: preset.topic,
                            difficulty: preset.difficulty,
                          }))
                        }
                        className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                          selected
                            ? 'bg-orange-600 border-orange-600 text-white shadow-sm'
                            : 'bg-white border-neutral-200 text-neutral-700 hover:border-orange-300 hover:bg-orange-50/50'
                        }`}
                      >
                        {preset.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Step 2: What Have Students Learned So Far */}
              <div className="rounded-xl border border-neutral-200 bg-neutral-50/80 p-3.5 space-y-2">
                <label className="block text-xs font-bold uppercase tracking-wider text-neutral-700">
                  2. What Have Students Learned So Far? (Prevents Unfamiliar Syntax)
                </label>
                <select
                  aria-label="What have students learned so far"
                  value={aiForm.learning_stage}
                  onChange={(e) => setAiForm({ ...aiForm, learning_stage: e.target.value as any })}
                  className="w-full rounded-xl border border-neutral-300 bg-white px-3 py-2 text-sm font-medium text-neutral-900"
                >
                  {LEARNING_STAGES.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.label}
                    </option>
                  ))}
                </select>
                {activeStageMeta?.beginnerSafe && (
                  <p className="text-[11px] font-medium text-orange-700 bg-orange-50 border border-orange-200 rounded-lg px-2.5 py-1.5">
                    Beginner-safe mode active: AI will <strong>never</strong> use <code>.split()</code>, <code>map()</code>, or lists, and multiple inputs will always appear on separate lines (e.g. one <code>int(input())</code> per line).
                  </p>
                )}
              </div>

              {/* Step 3: Count, Difficulty, Topic, Status */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-medium mb-1.5">How Many Questions *</label>
                  <div className="flex items-center gap-2">
                    {[3, 5, 10].map((n) => (
                      <button
                        key={n}
                        type="button"
                        onClick={() => setAiForm({ ...aiForm, count: n })}
                        className={`px-3 py-2 rounded-xl border text-xs font-bold transition ${
                          aiForm.count === n
                            ? 'bg-neutral-900 border-neutral-900 text-white'
                            : 'bg-white border-neutral-300 text-neutral-700 hover:bg-neutral-50'
                        }`}
                      >
                        {n}
                      </button>
                    ))}
                    <input
                      type="number"
                      aria-label="Custom question count"
                      min={1}
                      max={15}
                      required
                      value={aiForm.count}
                      onChange={(e) => setAiForm({ ...aiForm, count: Math.max(1, Math.min(15, Number(e.target.value) || 1)) })}
                      className="w-20 rounded-xl border border-neutral-300 px-3 py-2 text-sm font-semibold text-center"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium mb-1.5">Difficulty</label>
                  <div className="grid grid-cols-4 gap-1.5">
                    {(
                      [
                        { id: 'easy', label: 'Easy' },
                        { id: 'medium', label: 'Medium' },
                        { id: 'hard', label: 'Hard' },
                        { id: 'mixed', label: 'Mixed' },
                      ] as const
                    ).map((d) => (
                      <button
                        key={d.id}
                        type="button"
                        onClick={() => setAiForm({ ...aiForm, difficulty: d.id })}
                        className={`py-2 rounded-xl border text-xs font-semibold transition ${
                          aiForm.difficulty === d.id
                            ? 'bg-orange-600 border-orange-600 text-white'
                            : 'bg-white border-neutral-300 text-neutral-700 hover:bg-neutral-50'
                        }`}
                      >
                        {d.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium mb-1">Topic Focus</label>
                  <select
                    aria-label="Practice topic focus"
                    value={aiForm.topic}
                    onChange={(e) => setAiForm({ ...aiForm, topic: e.target.value })}
                    className="w-full rounded-xl border border-neutral-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="Mixed">Mixed (Auto from Student Level)</option>
                    {PRACTICE_TOPICS.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium mb-1">Publish Status</label>
                  <select
                    aria-label="Publish status"
                    value={aiForm.status}
                    onChange={(e) => setAiForm({ ...aiForm, status: e.target.value as any })}
                    className="w-full rounded-xl border border-neutral-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="published">Publish Immediately to Students</option>
                    <option value="draft">Save as Draft (Review First)</option>
                  </select>
                </div>
              </div>

              {/* Step 4: Assignment Target */}
              <div className="space-y-2.5 border border-neutral-200 rounded-xl p-3.5 bg-neutral-50/70">
                <div className="text-xs font-bold uppercase text-neutral-700">
                  3. Assign Generated Questions To Active Students
                </div>
                <label className="flex items-center gap-2 text-xs font-semibold text-neutral-800 cursor-pointer bg-white border border-neutral-200 rounded-lg px-3 py-2">
                  <input
                    type="checkbox"
                    checked={aiForm.assign_all}
                    onChange={(e) => setAiForm({ ...aiForm, assign_all: e.target.checked })}
                  />
                  Assign same questions to All Active Students ({activeStudentsList.length})
                </label>

                {!aiForm.assign_all && (
                  <div className="space-y-2 pt-1">
                    <div className="text-[11px] font-semibold text-neutral-600">Select Batch(es)</div>
                    <div className="flex flex-wrap gap-2">
                      {batches.map((b) => {
                        const checked = aiForm.batch_ids.includes(b.id);
                        const activeCnt = activeStudentsList.filter((s) =>
                          (s.batches || []).some((sb) => sb.id === b.id),
                        ).length;
                        return (
                          <label
                            key={b.id}
                            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs cursor-pointer ${
                              checked
                                ? 'border-orange-500 bg-orange-50 text-orange-800 font-semibold'
                                : 'border-neutral-200 bg-white text-neutral-700'
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) => toggleAiBatch(b.id, e.target.checked)}
                            />
                            <span>
                              {b.name} ({activeCnt} active)
                            </span>
                          </label>
                        );
                      })}
                      {batches.length === 0 && <span className="text-xs text-neutral-400">No batches available.</span>}
                    </div>
                  </div>
                )}
              </div>

              {/* Optional Advanced Section (Collapsed by Default so Admin Never Has to Guess) */}
              <div className="border border-neutral-200 rounded-xl bg-white">
                <button
                  type="button"
                  onClick={() => setShowAiAdvanced((v) => !v)}
                  className="w-full px-3.5 py-2 text-left text-xs font-semibold text-neutral-600 hover:text-neutral-900 flex items-center justify-between"
                >
                  <span>Optional: Custom Notes &amp; AI Model Override</span>
                  <span>{showAiAdvanced ? 'Hide ▲' : 'Show ▼'}</span>
                </button>
                {showAiAdvanced && (
                  <div className="px-3.5 pb-3.5 pt-1 border-t border-neutral-100 grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium mb-1">AI Provider Override (Optional)</label>
                      <select
                        value={aiForm.provider_override}
                        onChange={(e) => setAiForm({ ...aiForm, provider_override: e.target.value })}
                        className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
                      >
                        <option value="">Auto Failover Chain (Primary → Fallback)</option>
                        {enabledProviders.map((p) => (
                          <option key={p.provider} value={p.provider}>
                            {p.display_name} ({p.model_name})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-medium mb-1">Custom Notes (Optional)</label>
                      <input
                        value={aiForm.instructions}
                        onChange={(e) => setAiForm({ ...aiForm, instructions: e.target.value })}
                        placeholder="e.g. Focus on star patterns or multiplication table"
                        className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
                      />
                    </div>
                  </div>
                )}
              </div>
            </div>
          );
        })()}
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Practice Question"
        message={`Delete "${deleteTarget?.title}" and all its practice submissions?`}
        confirmLabel="Delete Question"
        danger
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
};
