import React, { useEffect, useMemo, useState } from 'react';
import { BookOpen, Plus, Search, Trash2 } from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface AdminQuestionItem {
  id: string;
  course_name: string;
  topic: string;
  difficulty: 'easy' | 'medium' | 'hard';
  question_type: 'mcq' | 'output_based' | 'coding';
  question_text: string;
  code_snippet?: string | null;
  marks: number;
  options: string[];
  correct_answer?: string | null;
  explanation?: string | null;
  starter_code?: string | null;
  is_ai_generated: boolean;
  is_approved: boolean;
  created_at: string;
}

export const AdminQuestionBankPage: React.FC = () => {
  const { showToast } = useToast();
  const [questions, setQuestions] = useState<AdminQuestionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [diffFilter, setDiffFilter] = useState('');
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<AdminQuestionItem | null>(null);

  const [form, setForm] = useState({
    course_name: 'Python Programming',
    topic: '',
    difficulty: 'easy' as 'easy' | 'medium' | 'hard',
    question_type: 'mcq' as 'mcq' | 'output_based' | 'coding',
    question_text: '',
    code_snippet: '',
    marks: 2,
    optionA: '',
    optionB: '',
    optionC: '',
    optionD: '',
    correct_answer: '',
    explanation: '',
    starter_code: '# Write your Python solution here\n',
  });

  const loadQuestions = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (typeFilter) qs.set('question_type', typeFilter);
      if (diffFilter) qs.set('difficulty', diffFilter);
      const data = await apiRequest<AdminQuestionItem[]>(`/admin/questions?${qs.toString()}`);
      setQuestions(Array.isArray(data) ? data : []);
    } catch (err: any) {
      showToast(err.message || 'Failed to load question bank', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadQuestions();
  }, [typeFilter, diffFilter]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return questions;
    return questions.filter(
      (item) =>
        item.question_text.toLowerCase().includes(q) ||
        item.topic.toLowerCase().includes(q) ||
        item.course_name.toLowerCase().includes(q),
    );
  }, [questions, search]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const options =
        form.question_type === 'mcq'
          ? [form.optionA, form.optionB, form.optionC, form.optionD].map((s) => s.trim()).filter(Boolean)
          : [];
      await apiRequest('/admin/questions', {
        method: 'POST',
        body: JSON.stringify({
          course_name: form.course_name,
          topic: form.topic,
          difficulty: form.difficulty,
          question_type: form.question_type,
          question_text: form.question_text,
          code_snippet: form.code_snippet || null,
          marks: Number(form.marks) || 2,
          options,
          correct_answer: form.question_type === 'coding' ? null : form.correct_answer || (options[0] ?? ''),
          explanation: form.explanation || null,
          starter_code: form.question_type === 'coding' ? form.starter_code : null,
          public_test_cases: [],
          hidden_test_cases: [],
          is_approved: true,
        }),
      });
      showToast('Question added to bank.', 'success');
      setShowCreateModal(false);
      loadQuestions();
    } catch (err: any) {
      showToast(err.message || 'Failed to create question', 'error');
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await apiRequest(`/admin/questions/${deleteTarget.id}`, { method: 'DELETE' });
      showToast('Question deleted from bank.', 'success');
      setDeleteTarget(null);
      loadQuestions();
    } catch (err: any) {
      showToast(err.message || 'Delete failed', 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-orange-600">
            <BookOpen className="w-3.5 h-3.5" /> Assessment Repository
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">Question Bank</h1>
          <p className="text-sm text-neutral-500">
            Manage reusable MCQ, Output Prediction, and Coding questions generated for examinations.
          </p>
        </div>
        <button
          onClick={() => setShowCreateModal(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2 text-sm font-semibold shadow-sm"
        >
          <Plus className="w-4 h-4" /> Add Question
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-neutral-400 absolute left-3.5 top-3" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by topic, course, or question text..."
            className="w-full rounded-xl border border-neutral-200 bg-white pl-10 pr-4 py-2 text-sm outline-none focus:border-orange-500"
          />
        </div>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-xl border border-neutral-200 bg-white px-3.5 py-2 text-sm outline-none"
        >
          <option value="">All Types</option>
          <option value="mcq">MCQ</option>
          <option value="output_based">Output Prediction</option>
          <option value="coding">Coding</option>
        </select>
        <select
          value={diffFilter}
          onChange={(e) => setDiffFilter(e.target.value)}
          className="rounded-xl border border-neutral-200 bg-white px-3.5 py-2 text-sm outline-none"
        >
          <option value="">All Difficulties</option>
          <option value="easy">Easy</option>
          <option value="medium">Medium</option>
          <option value="hard">Hard</option>
        </select>
      </div>

      {loading ? (
        <LoadingSpinner label="Loading question bank..." />
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-12 text-center text-sm text-neutral-500">
          No questions found in the bank for the selected filters.
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((q) => (
            <div key={q.id} className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm flex flex-col sm:flex-row sm:items-start justify-between gap-4">
              <div className="space-y-2 min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 text-xs font-semibold uppercase">
                    {q.question_type === 'output_based' ? 'Output Prediction' : q.question_type}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full bg-neutral-100 text-neutral-700 text-xs font-semibold capitalize">
                    {q.difficulty}
                  </span>
                  <span className="text-xs font-semibold text-neutral-600">{q.topic}</span>
                  <span className="text-xs text-neutral-400">• {q.marks} Marks</span>
                </div>
                <p className="text-sm font-medium text-neutral-900">{q.question_text}</p>
                {q.code_snippet && (
                  <pre className="rounded-xl bg-neutral-900 text-neutral-100 p-3 text-xs font-mono overflow-x-auto">
                    {q.code_snippet}
                  </pre>
                )}
              </div>
              <button
                onClick={() => setDeleteTarget(q)}
                title="Delete question"
                className="p-2 rounded-lg hover:bg-rose-50 text-rose-600 shrink-0 self-start"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
      )}

      <Modal
        open={showCreateModal}
        onClose={() => setShowCreateModal(false)}
        title="Add Question to Bank"
        size="lg"
        onSubmit={handleCreate}
        footer={
          <>
            <button type="button" onClick={() => setShowCreateModal(false)} className="px-4 py-2 rounded-xl border border-neutral-300 text-sm">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold">
              Save Question
            </button>
          </>
        }
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label className="block text-xs font-medium mb-1">Question Type</label>
            <select
              value={form.question_type}
              onChange={(e) => setForm({ ...form, question_type: e.target.value as any })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            >
              <option value="mcq">MCQ</option>
              <option value="output_based">Output Prediction</option>
              <option value="coding">Coding</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Difficulty</label>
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
            <label className="block text-xs font-medium mb-1">Marks</label>
            <input
              type="number"
              min={1}
              value={form.marks}
              onChange={(e) => setForm({ ...form, marks: Number(e.target.value) })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            />
          </div>
        </div>
        <div>
          <label className="block text-xs font-medium mb-1">Topic *</label>
          <input
            required
            value={form.topic}
            onChange={(e) => setForm({ ...form, topic: e.target.value })}
            placeholder="e.g. For Loops, Lists, Recursion"
            className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium mb-1">Question Text *</label>
          <textarea
            required
            rows={3}
            value={form.question_text}
            onChange={(e) => setForm({ ...form, question_text: e.target.value })}
            className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium mb-1">Code Snippet (optional)</label>
          <textarea
            rows={3}
            value={form.code_snippet}
            onChange={(e) => setForm({ ...form, code_snippet: e.target.value })}
            className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm font-mono"
          />
        </div>
        {form.question_type === 'mcq' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input placeholder="Option A" value={form.optionA} onChange={(e) => setForm({ ...form, optionA: e.target.value })} className="rounded-xl border border-neutral-300 px-3 py-2 text-sm" />
            <input placeholder="Option B" value={form.optionB} onChange={(e) => setForm({ ...form, optionB: e.target.value })} className="rounded-xl border border-neutral-300 px-3 py-2 text-sm" />
            <input placeholder="Option C" value={form.optionC} onChange={(e) => setForm({ ...form, optionC: e.target.value })} className="rounded-xl border border-neutral-300 px-3 py-2 text-sm" />
            <input placeholder="Option D" value={form.optionD} onChange={(e) => setForm({ ...form, optionD: e.target.value })} className="rounded-xl border border-neutral-300 px-3 py-2 text-sm" />
          </div>
        )}
        {form.question_type !== 'coding' && (
          <div>
            <label className="block text-xs font-medium mb-1">Correct Answer *</label>
            <input
              required
              value={form.correct_answer}
              onChange={(e) => setForm({ ...form, correct_answer: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            />
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Question"
        message="Remove this question from the repository?"
        confirmLabel="Delete Question"
        danger
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
};
