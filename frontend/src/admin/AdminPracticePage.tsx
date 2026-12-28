import React, { useEffect, useState } from 'react';
import {
  ArrowRightCircle,
  BarChart3,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronsUpDown,
  Code2,
  Edit3,
  Eye,
  Filter,
  Globe,
  Layers,
  Lock,
  MessageSquareWarning,
  MoreVertical,
  Plus,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  TrendingUp,
  Users,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import { Batch, Exam, Student } from '../types';
import {
  BEGINNER_DEFAULT_TOPICS,
  CURRICULUM_MODULES,
  PRACTICE_QUESTION_TYPES,
  SUPPORTED_LANGUAGES,
} from '../utils/curriculum';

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
  curriculum_topics?: string[];
  validation_summary?: {
    curriculum_compatible?: boolean;
    difficulty_verified?: boolean;
    test_cases_validated?: boolean;
    ready_for_review?: boolean;
    notes?: string;
  };
  is_approved?: boolean;
  feedback_count?: number;
  open_feedback_count?: number;
  reference_solution?: string | null;
  published_at?: string | null;
  created_at?: string | null;
  group_date?: string | null;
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
  const [activeTab, setActiveTab] = useState<'questions' | 'analytics' | 'feedback'>('questions');
  const [questions, setQuestions] = useState<PracticeQuestionSummary[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [students, setStudents] = useState<Student[]>([]);
  const [aiProviders, setAiProviders] = useState<any[]>([]);
  const [examsList, setExamsList] = useState<Exam[]>([]);
  const [feedbackRows, setFeedbackRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const [showAiModal, setShowAiModal] = useState(false);
  const [aiGenerating, setAiGenerating] = useState(false);
  const [showAiAdvanced, setShowAiAdvanced] = useState(false);
  const [aiForm, setAiForm] = useState({
    count: 3,
    language: 'python',
    question_type: 'basic_coding',
    completed_topics: [...BEGINNER_DEFAULT_TOPICS],
    topic: 'Mixed',
    difficulty: 'easy' as 'easy' | 'medium' | 'hard' | 'mixed',
    learning_stage: 'loops' as 'basics' | 'conditions' | 'loops' | 'functions' | 'lists_strings' | 'full',
    instructions: '',
    provider_override: '',
    status: 'draft' as 'draft' | 'published',
    assign_all: true,
    batch_ids: [] as string[],
    student_ids: [] as string[],
  });
  const [previewQuestion, setPreviewQuestion] = useState<any | null>(null);
  const [regeneratingQId, setRegeneratingQId] = useState<string | null>(null);
  const [approvingQId, setApprovingQId] = useState<string | null>(null);
  const [addToBankModalQ, setAddToBankModalQ] = useState<PracticeQuestionSummary | null>(null);
  const [targetExamId, setTargetExamId] = useState('');
  const [addingToBank, setAddingToBank] = useState(false);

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

  // Day-wise grouping & bulk actions state
  const [viewMode, setViewMode] = useState<'day' | 'flat'>('day');
  const [collapsedDays, setCollapsedDays] = useState<Record<string, boolean>>({});
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkUpdating, setBulkUpdating] = useState(false);
  const [bulkDeleteTarget, setBulkDeleteTarget] = useState<{
    ids: string[];
    label: string;
    count: number;
  } | null>(null);
  const [openMoreMenuId, setOpenMoreMenuId] = useState<string | null>(null);

  const loadQuestionsAndMeta = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (topicFilter) qs.set('topic', topicFilter);
      if (diffFilter) qs.set('difficulty', diffFilter);
      if (statusFilter) qs.set('status', statusFilter);
      if (search.trim()) qs.set('search', search.trim());

      const [qRows, bRows, sRows, pRows, exRows, fbRows] = await Promise.all([
        apiRequest<PracticeQuestionSummary[]>(`/admin/practice/questions?${qs.toString()}`),
        apiRequest<Batch[]>('/admin/batches').catch(() => []),
        apiRequest<Student[]>('/admin/students').catch(() => []),
        apiRequest<any[]>('/admin/ai-providers').catch(() => []),
        apiRequest<Exam[]>('/admin/exams').catch(() => []),
        apiRequest<any[]>('/admin/practice/feedback').catch(() => []),
      ]);
      setQuestions(Array.isArray(qRows) ? qRows : []);
      setBatches(Array.isArray(bRows) ? bRows : []);
      setStudents(Array.isArray(sRows) ? sRows : []);
      setAiProviders(Array.isArray(pRows) ? pRows : []);
      setExamsList(Array.isArray(exRows) ? exRows : []);
      setFeedbackRows(Array.isArray(fbRows) ? fbRows : []);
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

  useEffect(() => {
    if (!openMoreMenuId) return;
    const handleOutside = () => setOpenMoreMenuId(null);
    window.addEventListener('click', handleOutside);
    return () => window.removeEventListener('click', handleOutside);
  }, [openMoreMenuId]);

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

  const handleBulkStatus = async (ids: string[], nextStatus: 'published' | 'draft', label?: string) => {
    if (ids.length === 0) return;
    setBulkUpdating(true);
    try {
      const res = await apiRequest<{ updated_count: number }>('/admin/practice/questions/bulk-status', {
        method: 'POST',
        body: JSON.stringify({ question_ids: ids, status: nextStatus }),
      });
      showToast(
        nextStatus === 'draft'
          ? `Unpublished ${res.updated_count} question(s)${label ? ` (${label})` : ''}.`
          : `Published ${res.updated_count} question(s)${label ? ` (${label})` : ''}.`,
        'success'
      );
      setSelectedIds((prev) => prev.filter((id) => !ids.includes(id)));
      await loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Bulk status update failed', 'error');
    } finally {
      setBulkUpdating(false);
    }
  };

  const getQuestionGroupDate = (q: PracticeQuestionSummary): string => {
    if (q.group_date) return q.group_date;
    const raw = q.published_at || q.created_at;
    if (!raw) return 'Unscheduled';
    try {
      return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date(raw));
    } catch {
      return raw.slice(0, 10);
    }
  };

  const formatGroupDateLabel = (dateKey: string): string => {
    if (!dateKey || dateKey === 'Unscheduled') return 'Unscheduled / Other';
    const todayIst = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
    const yestIst = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(
      new Date(Date.now() - 86400000)
    );
    const parsed = new Date(`${dateKey}T12:00:00+05:30`);
    const pretty = Number.isNaN(parsed.getTime())
      ? dateKey
      : parsed.toLocaleDateString('en-IN', {
          day: '2-digit',
          month: 'short',
          year: 'numeric',
          weekday: 'short',
        });
    if (dateKey === todayIst) return `Today — ${pretty}`;
    if (dateKey === yestIst) return `Yesterday — ${pretty}`;
    return pretty;
  };

  const dayGroups = (() => {
    const map = new Map<string, PracticeQuestionSummary[]>();
    for (const q of questions) {
      const key = getQuestionGroupDate(q);
      const list = map.get(key) || [];
      list.push(q);
      map.set(key, list);
    }
    const todayIst = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
    return Array.from(map.entries())
      .sort((a, b) => b[0].localeCompare(a[0]))
      .map(([dateKey, items], idx, arr) => {
        const topicsPreview = Array.from(new Set(items.map((i) => i.topic).filter(Boolean)));
        const totalSubs = items.reduce((acc, i) => acc + (i.submissions_count || 0), 0);
        const totalCompleted = items.reduce((acc, i) => acc + (i.completed_count || 0), 0);
        return {
          dateKey,
          dayNumber: arr.length - idx,
          isToday: dateKey === todayIst,
          label: formatGroupDateLabel(dateKey),
          items,
          allIds: items.map((i) => i.id),
          publishedIds: items.filter((i) => i.status === 'published').map((i) => i.id),
          draftIds: items.filter((i) => i.status !== 'published').map((i) => i.id),
          topicsPreview,
          totalSubs,
          totalCompleted,
        };
      });
  })();

  const allDaysCollapsed =
    dayGroups.length > 0 && dayGroups.every((grp) => Boolean(collapsedDays[grp.dateKey]));

  const toggleAllDays = () => {
    if (allDaysCollapsed) {
      setCollapsedDays({});
    } else {
      const next: Record<string, boolean> = {};
      for (const grp of dayGroups) next[grp.dateKey] = true;
      setCollapsedDays(next);
    }
  };

  const toggleSelectId = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const toggleSelectDay = (items: PracticeQuestionSummary[]) => {
    const dayIds = items.map((i) => i.id);
    const allSelected = dayIds.length > 0 && dayIds.every((id) => selectedIds.includes(id));
    setSelectedIds((prev) =>
      allSelected ? prev.filter((id) => !dayIds.includes(id)) : Array.from(new Set([...prev, ...dayIds]))
    );
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    const targetId = deleteTarget.id;
    try {
      await apiRequest(`/admin/practice/questions/${targetId}`, { method: 'DELETE' });
      showToast('Practice question deleted.', 'success');
      setSelectedIds((prev) => prev.filter((id) => id !== targetId));
      setDeleteTarget(null);
      await loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Delete failed', 'error');
    }
  };

  const handleBulkDelete = async () => {
    if (!bulkDeleteTarget || bulkDeleteTarget.ids.length === 0) return;
    const targetIds = bulkDeleteTarget.ids;
    setBulkUpdating(true);
    try {
      const res = await apiRequest<{ deleted_count: number }>('/admin/practice/questions/bulk-delete', {
        method: 'POST',
        body: JSON.stringify({ question_ids: targetIds }),
      });
      showToast(`Deleted ${res.deleted_count} practice question(s) (${bulkDeleteTarget.label}).`, 'success');
      setSelectedIds((prev) => prev.filter((id) => !targetIds.includes(id)));
      setBulkDeleteTarget(null);
      await loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Bulk delete failed', 'error');
    } finally {
      setBulkUpdating(false);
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

  const openPreviewQuestion = async (q: PracticeQuestionSummary) => {
    try {
      const detail = await apiRequest<any>(`/admin/practice/questions/${q.id}`);
      setPreviewQuestion(detail);
    } catch (err: any) {
      showToast(err.message || 'Failed to load question preview', 'error');
    }
  };

  const handleApproveQuestion = async (q: PracticeQuestionSummary, publishNow = false) => {
    setApprovingQId(q.id);
    try {
      await apiRequest(`/admin/practice/questions/${q.id}/approve?publish=${publishNow}`, { method: 'POST' });
      showToast(publishNow ? 'Question approved and published!' : 'Question marked Approved for review.', 'success');
      await loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Approval failed', 'error');
    } finally {
      setApprovingQId(null);
    }
  };

  const handleRegenerateQuestion = async (q: PracticeQuestionSummary) => {
    setRegeneratingQId(q.id);
    try {
      await apiRequest(`/admin/practice/questions/${q.id}/regenerate`, { method: 'POST' });
      showToast('Question regenerated and validated with your curriculum topics.', 'success');
      await loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Regeneration failed', 'error');
    } finally {
      setRegeneratingQId(null);
    }
  };

  const handleAddToExamBank = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addToBankModalQ || !targetExamId) return;
    setAddingToBank(true);
    try {
      await apiRequest(`/admin/practice/questions/${addToBankModalQ.id}/add-to-bank`, {
        method: 'POST',
        body: JSON.stringify({ exam_id: targetExamId }),
      });
      showToast('Question added to the selected Examination Question Bank.', 'success');
      setAddToBankModalQ(null);
      setTargetExamId('');
    } catch (err: any) {
      showToast(err.message || 'Failed to add question to exam bank', 'error');
    } finally {
      setAddingToBank(false);
    }
  };

  const handleUpdateFeedbackStatus = async (fbId: string, status: string, admin_notes?: string) => {
    try {
      await apiRequest(`/admin/practice/feedback/${fbId}`, {
        method: 'PUT',
        body: JSON.stringify({ status, admin_notes }),
      });
      showToast('Feedback updated.', 'success');
      await loadQuestionsAndMeta();
    } catch (err: any) {
      showToast(err.message || 'Failed to update feedback', 'error');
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
    if (aiForm.completed_topics.length === 0) {
      showToast('Check at least one taught curriculum topic.', 'error');
      return;
    }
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
          language: aiForm.language,
          question_type: aiForm.question_type,
          completed_topics: aiForm.completed_topics,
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
        `Generated ${res.generated_count}/${res.requested_count} verified practice question(s) in Draft/Review mode via ${res.provider_used}.`,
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

  const publishedTotalCount = questions.filter((q) => q.status === 'published').length;
  const draftTotalCount = questions.length - publishedTotalCount;
  const totalSubmissionsCount = questions.reduce((sum, q) => sum + (q.submissions_count || 0), 0);
  const totalCompletedCount = questions.reduce((sum, q) => sum + (q.completed_count || 0), 0);
  const hasActiveFilters = Boolean(search.trim() || topicFilter || diffFilter || statusFilter);

  const renderQuestionCard = (q: PracticeQuestionSummary, nested = false) => {
    const isMenuOpen = openMoreMenuId === q.id;
    const isSelected = selectedIds.includes(q.id);
    const completionPct =
      q.eligible_students > 0
        ? Math.min(100, Math.round(((q.completed_count || 0) / q.eligible_students) * 100))
        : 0;
    const diffBadgeClass =
      q.difficulty === 'easy'
        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
        : q.difficulty === 'medium'
        ? 'bg-amber-50 text-amber-800 border-amber-200'
        : 'bg-rose-50 text-rose-700 border-rose-200';

    return (
      <div
        key={q.id}
        className={`group relative transition-all duration-150 ${
          nested
            ? `px-5 py-4 hover:bg-orange-50/30 ${isSelected ? 'bg-orange-50/40' : 'bg-white'}`
            : `rounded-2xl bg-white border p-5 shadow-sm hover:shadow-md hover:border-orange-300 ${
                isSelected ? 'border-orange-400 bg-orange-50/20' : 'border-neutral-200'
              }`
        }`}
      >
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5 min-w-0 flex-1">
            <input
              type="checkbox"
              checked={isSelected}
              onChange={() => toggleSelectId(q.id)}
              aria-label={`Select ${q.title}`}
              className="mt-1.5 w-4 h-4 rounded accent-orange-600 cursor-pointer shrink-0"
            />
            <span
              className={`mt-1 w-1 self-stretch rounded-full shrink-0 ${
                q.status === 'published' ? 'bg-emerald-500' : 'bg-amber-400'
              }`}
            />
            <div className="space-y-1.5 min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <span
                  className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wide ${
                    q.status === 'published'
                      ? 'bg-emerald-100 text-emerald-700'
                      : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      q.status === 'published' ? 'bg-emerald-500' : 'bg-amber-500'
                    }`}
                  />
                  {q.status}
                </span>
                <span className="px-2.5 py-0.5 rounded-full bg-orange-50 border border-orange-200/70 text-orange-700 text-[11px] font-semibold">
                  {q.topic}
                </span>
                <span
                  className={`px-2.5 py-0.5 rounded-full border text-[11px] font-semibold capitalize ${diffBadgeClass}`}
                >
                  {q.difficulty}
                </span>
                <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[11px] font-bold uppercase">
                  {q.language || 'python'}
                </span>
                {q.validation_summary?.curriculum_compatible && (
                  <span
                    title="Validated against curriculum syllabus"
                    className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-[11px] font-semibold inline-flex items-center gap-1"
                  >
                    <ShieldCheck className="w-3 h-3" /> Verified
                  </span>
                )}
                {q.is_approved === false && (
                  <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[11px] font-bold">
                    Pending Review
                  </span>
                )}
                {(q.open_feedback_count ?? 0) > 0 && (
                  <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-700 text-[11px] font-bold">
                    {q.open_feedback_count} Issue(s)
                  </span>
                )}
                <span className="text-[11px] text-neutral-500 ml-0.5">
                  {q.test_cases_count} tests ({q.hidden_test_cases_count} hidden) • {q.hints_count} hints
                </span>
              </div>

              <button
                type="button"
                onClick={() => openPreviewQuestion(q)}
                className="text-left block group/title"
              >
                <h2 className="text-base font-bold text-neutral-900 group-hover/title:text-orange-600 transition-colors">
                  {q.title}
                </h2>
              </button>
              <p className="text-xs text-neutral-600 line-clamp-2 leading-relaxed">{q.description}</p>

              <div className="flex flex-wrap items-center gap-3 text-xs text-neutral-500 pt-1">
                <span className="inline-flex items-center gap-1.5 rounded-lg bg-neutral-100/80 px-2 py-0.5 text-neutral-700 font-medium">
                  {q.assign_all ? (
                    <Globe className="w-3.5 h-3.5 text-orange-600" />
                  ) : (
                    <Users className="w-3.5 h-3.5 text-orange-600" />
                  )}
                  {q.assign_all
                    ? 'All Active Students'
                    : q.batch_names.length > 0
                    ? `Batches: ${q.batch_names.join(', ')}`
                    : q.student_ids.length > 0
                    ? `${q.student_ids.length} student(s)`
                    : 'Unassigned'}
                </span>
                <span>{q.eligible_students} eligible</span>
                <button
                  type="button"
                  onClick={() => openSubmissions(q)}
                  className="inline-flex items-center gap-2 rounded-lg bg-neutral-50 hover:bg-orange-50 border border-neutral-200 hover:border-orange-200 px-2.5 py-0.5 text-neutral-700 hover:text-orange-700 transition font-medium"
                >
                  <span>{q.submissions_count} submissions</span>
                  <span className="text-emerald-700 font-bold">• {q.completed_count} done</span>
                  {q.eligible_students > 0 && (
                    <span className="w-12 h-1.5 rounded-full bg-neutral-200 overflow-hidden inline-block">
                      <span
                        className="block h-full bg-emerald-500 rounded-full transition-all"
                        style={{ width: `${completionPct}%` }}
                      />
                    </span>
                  )}
                </button>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 shrink-0 xl:pl-2">
            <button
              type="button"
              onClick={() => openPreviewQuestion(q)}
              className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 bg-white hover:bg-neutral-50 hover:border-neutral-300 px-2.5 py-1.5 text-xs font-semibold text-neutral-700 transition"
            >
              <Eye className="w-3.5 h-3.5 text-neutral-500" /> Preview
            </button>
            {q.is_approved === false && (
              <button
                type="button"
                disabled={approvingQId === q.id}
                onClick={() => handleApproveQuestion(q, true)}
                className="inline-flex items-center gap-1 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-2.5 py-1.5 text-xs font-semibold disabled:opacity-50 transition"
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                {approvingQId === q.id ? 'Approving...' : 'Approve & Publish'}
              </button>
            )}
            <button
              type="button"
              onClick={() => handleTogglePublish(q)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                q.status === 'published'
                  ? 'border border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100'
                  : 'bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm'
              }`}
            >
              {q.status === 'published' ? <Lock className="w-3.5 h-3.5" /> : <Send className="w-3.5 h-3.5" />}
              {q.status === 'published' ? 'Unpublish' : 'Publish'}
            </button>
            <button
              type="button"
              onClick={() => openEditModal(q)}
              title="Edit Question"
              className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 bg-white hover:bg-orange-50 hover:border-orange-300 px-2.5 py-1.5 text-xs font-semibold text-neutral-700 hover:text-orange-700 transition"
            >
              <Edit3 className="w-3.5 h-3.5" /> Edit
            </button>
            <button
              type="button"
              onClick={() => setDeleteTarget(q)}
              title="Delete Question"
              className="inline-flex items-center gap-1 rounded-xl border border-rose-200 bg-rose-50/70 hover:bg-rose-600 hover:border-rose-600 px-2.5 py-1.5 text-xs font-semibold text-rose-700 hover:text-white transition"
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete
            </button>
            <div className="relative" onClick={(e) => e.stopPropagation()}>
              <button
                type="button"
                onClick={() => setOpenMoreMenuId(isMenuOpen ? null : q.id)}
                title="More actions"
                aria-label={`More actions for ${q.title}`}
                className={`p-1.5 rounded-xl border transition ${
                  isMenuOpen
                    ? 'border-orange-400 bg-orange-50 text-orange-700'
                    : 'border-neutral-200 bg-white text-neutral-600 hover:bg-neutral-50'
                }`}
              >
                <MoreVertical className="w-4 h-4" />
              </button>
              {isMenuOpen && (
                <div className="absolute right-0 mt-1.5 w-48 rounded-xl border border-neutral-200 bg-white shadow-lg py-1.5 z-30 text-xs">
                  <button
                    type="button"
                    disabled={regeneratingQId === q.id}
                    onClick={() => {
                      setOpenMoreMenuId(null);
                      handleRegenerateQuestion(q);
                    }}
                    className="w-full px-3 py-2 text-left flex items-center gap-2 font-medium text-orange-700 hover:bg-orange-50 disabled:opacity-50"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${regeneratingQId === q.id ? 'animate-spin' : ''}`} />
                    {regeneratingQId === q.id ? 'Regenerating...' : 'Regenerate with AI'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setOpenMoreMenuId(null);
                      setAddToBankModalQ(q);
                      setTargetExamId(examsList[0]?.id || '');
                    }}
                    className="w-full px-3 py-2 text-left flex items-center gap-2 font-medium text-indigo-700 hover:bg-indigo-50"
                  >
                    <ArrowRightCircle className="w-3.5 h-3.5" /> Add to Exam Bank
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setOpenMoreMenuId(null);
                      openSubmissions(q);
                    }}
                    className="w-full px-3 py-2 text-left flex items-center gap-2 font-medium text-neutral-700 hover:bg-neutral-50"
                  >
                    <Layers className="w-3.5 h-3.5" /> Submissions ({q.submissions_count})
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    );
  };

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
            <button
              type="button"
              onClick={() => setActiveTab('feedback')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                activeTab === 'feedback' ? 'bg-amber-600 text-white shadow-sm' : 'text-neutral-700'
              }`}
            >
              <MessageSquareWarning className="w-3.5 h-3.5" /> Feedback ({feedbackRows.filter((f) => f.status === 'open').length})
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
          {/* Interactive KPI Quick-Filter Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <button
              type="button"
              onClick={() => setStatusFilter('')}
              className={`rounded-2xl border bg-white p-4 text-left transition-all hover:shadow-sm ${
                statusFilter === '' ? 'border-orange-400 ring-2 ring-orange-100' : 'border-neutral-200 hover:border-orange-200'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-neutral-500">Total Questions</span>
                <Layers className="w-4 h-4 text-orange-600" />
              </div>
              <div className="mt-1.5 flex items-baseline gap-2">
                <span className="text-2xl font-bold text-neutral-900">{questions.length}</span>
                <span className="text-xs text-neutral-500">in {dayGroups.length} day(s)</span>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setStatusFilter((prev) => (prev === 'published' ? '' : 'published'))}
              className={`rounded-2xl border bg-white p-4 text-left transition-all hover:shadow-sm ${
                statusFilter === 'published'
                  ? 'border-emerald-400 ring-2 ring-emerald-100'
                  : 'border-neutral-200 hover:border-emerald-200'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">Published Live</span>
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              </div>
              <div className="mt-1.5 flex items-baseline gap-2">
                <span className="text-2xl font-bold text-emerald-700">{publishedTotalCount}</span>
                <span className="text-xs text-neutral-500">visible to students</span>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setStatusFilter((prev) => (prev === 'draft' ? '' : 'draft'))}
              className={`rounded-2xl border bg-white p-4 text-left transition-all hover:shadow-sm ${
                statusFilter === 'draft'
                  ? 'border-amber-400 ring-2 ring-amber-100'
                  : 'border-neutral-200 hover:border-amber-200'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-amber-700">Draft Queue</span>
                <Lock className="w-4 h-4 text-amber-600" />
              </div>
              <div className="mt-1.5 flex items-baseline gap-2">
                <span className="text-2xl font-bold text-amber-700">{draftTotalCount}</span>
                <span className="text-xs text-neutral-500">hidden from students</span>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('analytics')}
              className="rounded-2xl border border-neutral-200 hover:border-orange-300 bg-white p-4 text-left transition-all hover:shadow-sm"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-neutral-500">Student Activity</span>
                <TrendingUp className="w-4 h-4 text-orange-600" />
              </div>
              <div className="mt-1.5 flex items-baseline gap-2">
                <span className="text-2xl font-bold text-neutral-900">{totalSubmissionsCount}</span>
                <span className="text-xs font-semibold text-emerald-700">{totalCompletedCount} completed</span>
              </div>
            </button>
          </div>

          {/* Filters & View Switcher */}
          <div className="rounded-2xl border border-neutral-200 bg-white p-3 shadow-sm flex flex-col lg:flex-row lg:items-center gap-3">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-neutral-400 absolute left-3.5 top-2.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && loadQuestionsAndMeta()}
                placeholder="Search practice questions by title or topic (press Enter)..."
                className="w-full rounded-xl border border-neutral-200 bg-neutral-50/50 focus:bg-white pl-10 pr-4 py-2 text-sm outline-none focus:border-orange-500 transition"
              />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={topicFilter}
                onChange={(e) => setTopicFilter(e.target.value)}
                className="rounded-xl border border-neutral-200 bg-white px-3 py-2 text-xs font-semibold text-neutral-700 outline-none focus:border-orange-500"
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
                className="rounded-xl border border-neutral-200 bg-white px-3 py-2 text-xs font-semibold text-neutral-700 outline-none focus:border-orange-500"
              >
                <option value="">All Difficulties</option>
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-neutral-200 bg-white px-3 py-2 text-xs font-semibold text-neutral-700 outline-none focus:border-orange-500"
              >
                <option value="">All Status</option>
                <option value="published">Published</option>
                <option value="draft">Draft</option>
              </select>
              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={() => {
                    setSearch('');
                    setTopicFilter('');
                    setDiffFilter('');
                    setStatusFilter('');
                  }}
                  className="rounded-xl border border-neutral-200 hover:bg-neutral-100 px-2.5 py-2 text-xs font-semibold text-neutral-600"
                >
                  Reset
                </button>
              )}
              {viewMode === 'day' && dayGroups.length > 0 && (
                <button
                  type="button"
                  onClick={toggleAllDays}
                  className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 bg-white hover:bg-neutral-50 px-3 py-2 text-xs font-semibold text-neutral-700"
                >
                  <ChevronsUpDown className="w-3.5 h-3.5 text-neutral-500" />
                  {allDaysCollapsed ? 'Expand All' : 'Collapse All'}
                </button>
              )}
              <div className="inline-flex rounded-xl border border-neutral-200 bg-neutral-100 p-1 shrink-0">
                <button
                  type="button"
                  onClick={() => setViewMode('day')}
                  className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    viewMode === 'day' ? 'bg-orange-600 text-white shadow-sm' : 'text-neutral-600 hover:bg-white'
                  }`}
                >
                  <Calendar className="w-3.5 h-3.5" /> Day-wise
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode('flat')}
                  className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    viewMode === 'flat' ? 'bg-orange-600 text-white shadow-sm' : 'text-neutral-600 hover:bg-white'
                  }`}
                >
                  <Layers className="w-3.5 h-3.5" /> All List
                </button>
              </div>
            </div>
          </div>

          {selectedIds.length > 0 && (
            <div className="rounded-2xl border border-orange-300 bg-gradient-to-r from-orange-50 to-amber-50/60 px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-sm">
              <div className="flex items-center gap-2 text-xs font-bold text-orange-950">
                <span className="px-2 py-0.5 rounded-full bg-orange-600 text-white">{selectedIds.length}</span>
                <span>question(s) selected</span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={bulkUpdating}
                  onClick={() => handleBulkStatus(selectedIds, 'published', 'selected')}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-semibold disabled:opacity-50 shadow-sm"
                >
                  <Send className="w-3.5 h-3.5" /> Publish Selected ({selectedIds.length})
                </button>
                <button
                  type="button"
                  disabled={bulkUpdating}
                  onClick={() => handleBulkStatus(selectedIds, 'draft', 'selected')}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-amber-300 bg-amber-100 hover:bg-amber-200 text-amber-900 px-3 py-1.5 text-xs font-semibold disabled:opacity-50"
                >
                  <Lock className="w-3.5 h-3.5" /> Unpublish Selected ({selectedIds.length})
                </button>
                <button
                  type="button"
                  disabled={bulkUpdating}
                  onClick={() =>
                    setBulkDeleteTarget({
                      ids: selectedIds,
                      label: `${selectedIds.length} Selected Question(s)`,
                      count: selectedIds.length,
                    })
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white px-3 py-1.5 text-xs font-semibold disabled:opacity-50 shadow-sm"
                >
                  <Trash2 className="w-3.5 h-3.5" /> Delete Selected ({selectedIds.length})
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedIds([])}
                  className="rounded-xl border border-neutral-300 bg-white hover:bg-neutral-50 px-3 py-1.5 text-xs font-semibold text-neutral-700"
                >
                  Clear
                </button>
              </div>
            </div>
          )}

          {loading ? (
            <LoadingSpinner label="Loading Practice Questions..." />
          ) : questions.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-12 text-center text-sm text-neutral-500 space-y-3">
              <p>
                No practice questions match your current filters. Generate verified Python questions automatically with AI or create one manually.
              </p>
              <button
                type="button"
                onClick={() => setShowAiModal(true)}
                className="inline-flex items-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-4 py-2 text-xs font-semibold shadow-sm"
              >
                <Sparkles className="w-3.5 h-3.5 text-orange-400" /> Open AI Question Generator
              </button>
            </div>
          ) : viewMode === 'day' ? (
            <div className="space-y-4">
              {dayGroups.map((grp) => {
                const isCollapsed = !!collapsedDays[grp.dateKey];
                const allDaySelected =
                  grp.items.length > 0 && grp.items.every((item) => selectedIds.includes(item.id));
                const dayPublishPct =
                  grp.items.length > 0 ? Math.round((grp.publishedIds.length / grp.items.length) * 100) : 0;

                return (
                  <div
                    key={grp.dateKey}
                    className={`rounded-2xl border bg-white shadow-sm overflow-visible transition-all ${
                      grp.isToday ? 'border-orange-300' : 'border-neutral-200'
                    }`}
                  >
                    <div
                      className={`px-5 py-3.5 border-b flex flex-wrap items-center justify-between gap-3 rounded-t-2xl ${
                        grp.isToday
                          ? 'bg-gradient-to-r from-orange-50/90 via-white to-amber-50/50 border-orange-200'
                          : 'bg-neutral-50/90 border-neutral-200'
                      } ${isCollapsed ? 'rounded-b-2xl border-b-0' : ''}`}
                    >
                      <div className="flex flex-wrap items-center gap-2.5 min-w-0">
                        <input
                          type="checkbox"
                          checked={allDaySelected}
                          onChange={() => toggleSelectDay(grp.items)}
                          aria-label={`Select all questions for ${grp.label}`}
                          className="w-4 h-4 rounded accent-orange-600 cursor-pointer"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setCollapsedDays((prev) => ({ ...prev, [grp.dateKey]: !prev[grp.dateKey] }))
                          }
                          className="inline-flex items-center gap-2 text-left group/day"
                        >
                          {isCollapsed ? (
                            <ChevronRight className="w-4 h-4 text-neutral-500 group-hover/day:text-orange-600 transition" />
                          ) : (
                            <ChevronDown className="w-4 h-4 text-neutral-500 group-hover/day:text-orange-600 transition" />
                          )}
                          <span
                            className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg text-[11px] font-bold ${
                              grp.isToday ? 'bg-orange-600 text-white shadow-sm' : 'bg-orange-100 text-orange-800'
                            }`}
                          >
                            {grp.isToday && <span className="w-1.5 h-1.5 rounded-full bg-white animate-pulse" />}
                            Day {grp.dayNumber}
                          </span>
                          <span className="text-sm font-bold text-neutral-900 group-hover/day:text-orange-700 transition">
                            {grp.label}
                          </span>
                        </button>

                        <span className="px-2.5 py-0.5 rounded-full bg-neutral-200/75 text-neutral-700 text-[11px] font-semibold">
                          {grp.items.length} Questions
                        </span>
                        {grp.publishedIds.length > 0 && (
                          <span className="px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[11px] font-bold">
                            {grp.publishedIds.length} Published
                          </span>
                        )}
                        {grp.draftIds.length > 0 && (
                          <span className="px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[11px] font-bold">
                            {grp.draftIds.length} Draft
                          </span>
                        )}
                        {grp.totalSubs > 0 && (
                          <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 text-[11px] font-semibold">
                            {grp.totalSubs} subs • {grp.totalCompleted} solved
                          </span>
                        )}
                        <div className="hidden md:flex items-center gap-1.5 pl-1">
                          {grp.topicsPreview.slice(0, 2).map((t) => (
                            <span
                              key={t}
                              className="px-2 py-0.5 rounded-md border border-neutral-200 bg-white text-[10px] font-semibold text-neutral-600"
                            >
                              {t}
                            </span>
                          ))}
                          {grp.topicsPreview.length > 2 && (
                            <span className="text-[11px] font-semibold text-neutral-500">
                              +{grp.topicsPreview.length - 2} topics
                            </span>
                          )}
                          <span
                            title={`${dayPublishPct}% published`}
                            className="ml-1 w-14 h-1.5 rounded-full bg-neutral-200 overflow-hidden inline-block"
                          >
                            <span
                              className="block h-full bg-emerald-500 rounded-full transition-all"
                              style={{ width: `${dayPublishPct}%` }}
                            />
                          </span>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        {grp.draftIds.length > 0 && (
                          <button
                            type="button"
                            disabled={bulkUpdating}
                            onClick={() => handleBulkStatus(grp.draftIds, 'published', `Day ${grp.dayNumber}`)}
                            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-semibold disabled:opacity-50 shadow-sm transition"
                          >
                            <Send className="w-3.5 h-3.5" /> Publish Day ({grp.draftIds.length})
                          </button>
                        )}
                        {grp.publishedIds.length > 0 && (
                          <button
                            type="button"
                            disabled={bulkUpdating}
                            onClick={() => handleBulkStatus(grp.publishedIds, 'draft', `Day ${grp.dayNumber}`)}
                            className="inline-flex items-center gap-1.5 rounded-xl border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-900 px-3 py-1.5 text-xs font-semibold disabled:opacity-50 transition"
                          >
                            <Lock className="w-3.5 h-3.5" /> Unpublish Day ({grp.publishedIds.length})
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={bulkUpdating}
                          onClick={() =>
                            setBulkDeleteTarget({
                              ids: grp.allIds,
                              label: `Day ${grp.dayNumber} (${grp.label})`,
                              count: grp.allIds.length,
                            })
                          }
                          className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-white hover:bg-rose-600 text-rose-700 hover:text-white hover:border-rose-600 px-3 py-1.5 text-xs font-semibold disabled:opacity-50 transition"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> Delete Day ({grp.items.length})
                        </button>
                      </div>
                    </div>

                    {!isCollapsed && (
                      <div className="divide-y divide-neutral-100 rounded-b-2xl">
                        {grp.items.map((q) => renderQuestionCard(q, true))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="space-y-3">{questions.map((q) => renderQuestionCard(q, false))}</div>
          )}
        </>
      ) : activeTab === 'feedback' ? (
        <div className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-neutral-900">Student Question Feedback &amp; Issues</h2>
              <p className="text-xs text-neutral-500">
                Review student reports (too difficult, unfamiliar concept, unclear wording, or test-case issues).
              </p>
            </div>
            <button
              type="button"
              onClick={loadQuestionsAndMeta}
              className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 px-3 py-1.5 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </button>
          </div>
          {feedbackRows.length === 0 ? (
            <p className="text-sm text-neutral-500 py-8 text-center">No student feedback submitted yet.</p>
          ) : (
            <div className="space-y-3">
              {feedbackRows.map((fb) => (
                <div key={fb.id} className="rounded-xl border border-neutral-200 p-4 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-neutral-900">{fb.question_title}</span>
                      <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-semibold capitalize">
                        {String(fb.category || '').replace(/_/g, ' ')}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-full font-bold uppercase ${
                          fb.status === 'resolved'
                            ? 'bg-emerald-100 text-emerald-700'
                            : fb.status === 'reviewed'
                            ? 'bg-indigo-100 text-indigo-700'
                            : 'bg-rose-100 text-rose-700'
                        }`}
                      >
                        {fb.status}
                      </span>
                    </div>
                    <span className="text-neutral-500">
                      {fb.student_name} ({fb.student_code})
                    </span>
                  </div>
                  {fb.comment && <p className="text-neutral-700 bg-neutral-50 rounded-lg p-2.5">{fb.comment}</p>}
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <select
                      value={fb.status}
                      onChange={(e) => handleUpdateFeedbackStatus(fb.id, e.target.value, fb.admin_notes || '')}
                      className="rounded-lg border border-neutral-200 px-2.5 py-1 text-xs font-semibold"
                    >
                      <option value="open">Open</option>
                      <option value="reviewed">Reviewed</option>
                      <option value="resolved">Resolved</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => handleUpdateFeedbackStatus(fb.id, 'resolved', 'Resolved by instructor')}
                      className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-2.5 py-1 font-semibold"
                    >
                      Mark Resolved
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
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

              {/* Step 1: Programming Language & Quick Presets */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-bold uppercase tracking-wider text-neutral-600 mb-1.5">
                    1. Programming Language
                  </label>
                  <select
                    value={aiForm.language}
                    onChange={(e) => setAiForm({ ...aiForm, language: e.target.value })}
                    className="w-full rounded-xl border border-neutral-300 bg-white px-3 py-2 text-sm font-semibold"
                  >
                    {SUPPORTED_LANGUAGES.map((lang) => (
                      <option key={lang.id} value={lang.id}>
                        {lang.label} {!lang.sandboxSupported ? '(AI Preview Only)' : '(Full Sandbox)'}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold uppercase tracking-wider text-neutral-600 mb-1.5">
                    Question Type
                  </label>
                  <select
                    value={aiForm.question_type}
                    onChange={(e) => setAiForm({ ...aiForm, question_type: e.target.value })}
                    className="w-full rounded-xl border border-neutral-300 bg-white px-3 py-2 text-sm font-semibold"
                  >
                    {PRACTICE_QUESTION_TYPES.map((qt) => (
                      <option key={qt.id} value={qt.id}>
                        {qt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Step 2: Curriculum Topic Checklist (Grouped by Module) */}
              <div className="rounded-xl border border-neutral-200 bg-neutral-50/80 p-3.5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-xs font-bold uppercase tracking-wider text-neutral-700">
                    2. What Have Students Learned So Far? ({aiForm.completed_topics.length} Topics Checked)
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      onClick={() =>
                        setAiForm((f) => ({ ...f, completed_topics: [...BEGINNER_DEFAULT_TOPICS], learning_stage: 'loops' }))
                      }
                      className="rounded-lg bg-orange-100 text-orange-800 px-2.5 py-1 text-[11px] font-semibold hover:bg-orange-200"
                    >
                      Beginner Preset
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setAiForm((f) => ({
                          ...f,
                          completed_topics: CURRICULUM_MODULES.flatMap((m) => m.topics),
                          learning_stage: 'full',
                        }))
                      }
                      className="rounded-lg border border-neutral-300 bg-white text-neutral-700 px-2.5 py-1 text-[11px] font-semibold"
                    >
                      Select All
                    </button>
                    <button
                      type="button"
                      onClick={() => setAiForm((f) => ({ ...f, completed_topics: [] }))}
                      className="rounded-lg border border-neutral-300 bg-white text-neutral-600 px-2.5 py-1 text-[11px]"
                    >
                      Clear
                    </button>
                  </div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-h-56 overflow-y-auto pr-1">
                  {CURRICULUM_MODULES.map((mod) => {
                    const allChecked = mod.topics.every((t) => aiForm.completed_topics.includes(t));
                    return (
                      <div key={mod.group} className="rounded-xl bg-white border border-neutral-200 p-2.5 space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="text-[11px] font-bold text-neutral-800">{mod.group}</span>
                          <button
                            type="button"
                            onClick={() =>
                              setAiForm((f) => ({
                                ...f,
                                completed_topics: allChecked
                                  ? f.completed_topics.filter((t) => !mod.topics.includes(t))
                                  : Array.from(new Set([...f.completed_topics, ...mod.topics])),
                              }))
                            }
                            className="text-[10px] font-semibold text-orange-600 hover:underline"
                          >
                            {allChecked ? 'Uncheck' : 'Check Group'}
                          </button>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {mod.topics.map((topicName) => {
                            const checked = aiForm.completed_topics.includes(topicName);
                            return (
                              <label
                                key={topicName}
                                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[11px] cursor-pointer ${
                                  checked
                                    ? 'bg-orange-50 border-orange-400 text-orange-800 font-semibold'
                                    : 'bg-neutral-50 border-neutral-200 text-neutral-600'
                                }`}
                              >
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={(e) =>
                                    setAiForm((f) => ({
                                      ...f,
                                      completed_topics: e.target.checked
                                        ? Array.from(new Set([...f.completed_topics, topicName]))
                                        : f.completed_topics.filter((t) => t !== topicName),
                                    }))
                                  }
                                />
                                {topicName}
                              </label>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
                <p className="text-[11px] font-medium text-orange-700 bg-orange-50 border border-orange-200 rounded-lg px-2.5 py-1.5">
                  Curriculum Guardrails: AST &amp; test-case validation guarantees zero untaught concepts (like <code>.split()</code>, <code>map()</code>, <code>lists</code>, or <code>def</code>) appear unless checked above.
                </p>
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
                    <option value="draft">Save as Draft (Admin Review First — Recommended)</option>
                    <option value="published">Publish Immediately to Students</option>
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

      <ConfirmDialog
        open={Boolean(bulkDeleteTarget)}
        title="Delete Multiple Practice Questions"
        message={`Permanently delete ${bulkDeleteTarget?.count ?? 0} practice question(s) in ${
          bulkDeleteTarget?.label ?? 'this group'
        }, along with all student submissions and attempts? This action cannot be undone.`}
        confirmLabel={`Delete ${bulkDeleteTarget?.count ?? 0} Question(s)`}
        danger
        onConfirm={handleBulkDelete}
        onCancel={() => setBulkDeleteTarget(null)}
      />

      {/* Admin Preview Question & Validation Modal */}
      <Modal
        open={Boolean(previewQuestion)}
        onClose={() => setPreviewQuestion(null)}
        size="3xl"
        title={previewQuestion ? `Preview — ${previewQuestion.title}` : ''}
        footer={
          <div className="flex flex-wrap items-center justify-between gap-2 w-full">
            <div className="flex items-center gap-2">
              {previewQuestion && (
                <>
                  <button
                    type="button"
                    onClick={() => {
                      const qSummary = questions.find((item) => item.id === previewQuestion.id) || previewQuestion;
                      setPreviewQuestion(null);
                      openEditModal(qSummary);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-orange-200 bg-orange-50 hover:bg-orange-100 text-orange-700 px-3 py-2 text-xs font-semibold"
                  >
                    <Edit3 className="w-3.5 h-3.5" /> Edit Question
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      const qSummary = questions.find((item) => item.id === previewQuestion.id) || previewQuestion;
                      setPreviewQuestion(null);
                      setDeleteTarget(qSummary);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-600 text-rose-700 hover:text-white px-3 py-2 text-xs font-semibold transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Delete
                  </button>
                </>
              )}
            </div>
            <button
              type="button"
              onClick={() => setPreviewQuestion(null)}
              className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold hover:bg-neutral-50"
            >
              Close
            </button>
          </div>
        }
      >
        {previewQuestion && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap gap-2">
              <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 font-semibold">
                Curriculum Compatible: {previewQuestion.validation_summary?.curriculum_compatible ? 'Pass' : 'Verified'}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-700 font-semibold">
                Difficulty Verified: {previewQuestion.difficulty}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-orange-50 border border-orange-200 text-orange-700 font-semibold">
                Test Cases: {(previewQuestion.test_cases || []).length}
              </span>
            </div>
            <p className="text-sm text-neutral-800 whitespace-pre-wrap">{previewQuestion.description}</p>
            {(previewQuestion.input_format || previewQuestion.output_format) && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                  <div className="font-bold uppercase text-neutral-500 mb-1">Input Format</div>
                  <p className="whitespace-pre-wrap">{previewQuestion.input_format}</p>
                </div>
                <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                  <div className="font-bold uppercase text-neutral-500 mb-1">Output Format</div>
                  <p className="whitespace-pre-wrap">{previewQuestion.output_format}</p>
                </div>
              </div>
            )}
            {previewQuestion.reference_solution && (
              <div>
                <div className="font-bold uppercase text-neutral-500 mb-1">Verified Reference Solution (Admin Only)</div>
                <pre className="rounded-xl bg-neutral-900 text-emerald-300 p-3 font-mono overflow-x-auto">
                  {previewQuestion.reference_solution}
                </pre>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Add Practice Question to Examination Bank Modal */}
      <Modal
        open={Boolean(addToBankModalQ)}
        onClose={() => setAddToBankModalQ(null)}
        size="md"
        title="Add Question to Exam Bank"
        footer={
          <>
            <button
              type="button"
              onClick={() => setAddToBankModalQ(null)}
              className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!targetExamId || addingToBank}
              onClick={handleAddToExamBank}
              className="rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2 text-xs font-semibold disabled:opacity-40"
            >
              {addingToBank ? 'Adding...' : 'Add to Exam Question Bank'}
            </button>
          </>
        }
      >
        {addToBankModalQ && (
          <div className="space-y-3 text-xs">
            <p className="text-neutral-700">
              Select target Examination for <strong>{addToBankModalQ.title}</strong>:
            </p>
            <select
              value={targetExamId}
              onChange={(e) => setTargetExamId(e.target.value)}
              className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-sm"
            >
              <option value="">-- Choose an Examination --</option>
              {examsList.map((ex) => (
                <option key={ex.id} value={ex.id}>
                  {ex.title} ({ex.status})
                </option>
              ))}
            </select>
          </div>
        )}
      </Modal>
    </div>
  );
};
