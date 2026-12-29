import React, { useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Database,
  Download,
  Edit3,
  Eye,
  FileSpreadsheet,
  FolderKanban,
  Globe,
  Layers,
  Lock,
  MessageSquareWarning,
  Play,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  Users,
} from 'lucide-react';
import { BatchAnalyticsAccessModal } from '../components/BatchAnalyticsAccessModal';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadFileWithAuth } from '../services/api';
import { Batch, Student } from '../types';

type AdminTab =
  | 'overview'
  | 'access'
  | 'curriculum'
  | 'generator'
  | 'questions'
  | 'sets'
  | 'datasets'
  | 'progress'
  | 'feedback';

const TOPIC_STATUS_OPTIONS = [
  { value: 'not_taught', label: 'Not Taught', tone: 'bg-neutral-100 text-neutral-700' },
  { value: 'currently_teaching', label: 'Currently Teaching', tone: 'bg-sky-100 text-sky-800' },
  { value: 'taught', label: 'Taught', tone: 'bg-emerald-100 text-emerald-700' },
  { value: 'available_for_practice', label: 'Available for Practice', tone: 'bg-orange-100 text-orange-800' },
  { value: 'archived', label: 'Archived', tone: 'bg-neutral-200 text-neutral-600' },
];

const LEVEL_OPTIONS = [
  { id: 'learn_understand', label: 'Learn & Understand' },
  { id: 'guided_coding', label: 'Guided Coding' },
  { id: 'independent_coding', label: 'Independent Coding' },
  { id: 'real_world', label: 'Real-World Application' },
];

const QUESTION_TYPE_OPTIONS = [
  { id: 'mcq', label: 'Multiple Choice' },
  { id: 'output_prediction', label: 'Output Prediction' },
  { id: 'identify_code', label: 'Identify Correct Code' },
  { id: 'fill_blanks', label: 'Fill in the Blanks' },
  { id: 'debugging', label: 'Debugging' },
  { id: 'guided_coding', label: 'Guided Coding' },
  { id: 'independent_coding', label: 'Independent Coding' },
  { id: 'dataset_analysis', label: 'Dataset Analysis' },
  { id: 'visualization', label: 'Visualization Task' },
];

export const AdminDataAnalyticsPage: React.FC = () => {
  const { showToast } = useToast();
  const [tab, setTab] = useState<AdminTab>('overview');
  const [loading, setLoading] = useState(true);

  const [overview, setOverview] = useState<any>(null);
  const [courses, setCourses] = useState<any[]>([]);
  const [questions, setQuestions] = useState<any[]>([]);
  const [practiceSets, setPracticeSets] = useState<any[]>([]);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [progress, setProgress] = useState<any>(null);
  const [feedbackRows, setFeedbackRows] = useState<any[]>([]);
  const [genLogs, setGenLogs] = useState<any[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [students, setStudents] = useState<Student[]>([]);

  const [expandedModules, setExpandedModules] = useState<Record<string, boolean>>({});
  const [topicModal, setTopicModal] = useState<any | null>(null);
  const [lessonModal, setLessonModal] = useState<any | null>(null);
  const [moduleModal, setModuleModal] = useState<any | null>(null);

  // Guided AI Generator Wizard State
  const [genForm, setGenForm] = useState({
    course_id: '',
    library: 'numpy',
    module_id: '',
    topic_ids: [] as string[],
    practice_level: 'guided_coding',
    difficulty: 'easy',
    count: 5,
    question_types: ['guided_coding'] as string[],
    dataset_id: '',
    additional_instructions: '',
  });
  const [generating, setGenerating] = useState(false);
  const [latestGenResult, setLatestGenResult] = useState<any | null>(null);

  // Question Bank Filter & Modal State
  const [qLibFilter, setQLibFilter] = useState('');
  const [qStatusFilter, setQStatusFilter] = useState('');
  const [verifyOutput, setVerifyOutput] = useState<Record<string, any>>({});
  const [verifyingId, setVerifyingId] = useState<string | null>(null);
  const [regeneratingId, setRegeneratingId] = useState<string | null>(null);
  const [questionModal, setQuestionModal] = useState<any | null>(null);
  const [deleteQTarget, setDeleteQTarget] = useState<any | null>(null);

  // Practice Set Modal State
  const [setModal, setSetModal] = useState<any | null>(null);
  const [savingSet, setSavingSet] = useState(false);

  // Dataset Upload & Preview Modal
  const [datasetPreview, setDatasetPreview] = useState<any | null>(null);
  const [uploadDatasetOpen, setUploadDatasetOpen] = useState(false);
  const [dsForm, setDsForm] = useState({
    name: '',
    filename: '',
    category: 'Education',
    difficulty: 'easy',
    description: '',
    csv_content: '',
  });
  const [dsFile, setDsFile] = useState<File | null>(null);

  // Student Detail Modal & Access Control Report
  const [progressBatch, setProgressBatch] = useState('');
  const [studentDetail, setStudentDetail] = useState<any | null>(null);
  const [accessOverview, setAccessOverview] = useState<any | null>(null);
  const [accessModalBatch, setAccessModalBatch] = useState<{ id: string; name: string } | null>(null);
  const [overrideForm, setOverrideForm] = useState({
    student_id: '',
    override_mode: 'grant' as 'grant' | 'restrict' | 'inherit',
    enabled_libraries: ['python_foundation', 'numpy'] as string[],
    reason: '',
  });
  const [savingOverride, setSavingOverride] = useState(false);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [ov, cr, qs, ps, ds, pg, fb, gl, bt, st, ao] = await Promise.all([
        apiRequest<any>('/admin/analytics/overview'),
        apiRequest<any[]>('/admin/analytics/courses'),
        apiRequest<any[]>('/admin/analytics/questions'),
        apiRequest<any[]>('/admin/analytics/practice-sets'),
        apiRequest<any[]>('/admin/analytics/datasets'),
        apiRequest<any>(`/admin/analytics/progress${progressBatch ? `?batch_id=${progressBatch}` : ''}`),
        apiRequest<any[]>('/admin/analytics/feedback'),
        apiRequest<any[]>('/admin/analytics/generation-logs'),
        apiRequest<Batch[]>('/admin/batches').catch(() => []),
        apiRequest<Student[]>('/admin/students').catch(() => []),
        apiRequest<any>('/admin/analytics/access-overview').catch(() => null),
      ]);
      setOverview(ov);
      setCourses(cr || []);
      setQuestions(qs || []);
      setPracticeSets(ps || []);
      setDatasets(ds || []);
      setProgress(pg);
      setFeedbackRows(fb || []);
      setGenLogs(gl || []);
      setBatches(bt || []);
      setStudents(st || []);
      setAccessOverview(ao);

      if (cr?.length > 0 && !genForm.course_id) {
        const firstCourse = cr[0];
        const firstMod = firstCourse.modules?.[0];
        setGenForm((f) => ({
          ...f,
          course_id: firstCourse.id,
          library: firstMod?.library || 'numpy',
          module_id: firstMod?.id || '',
        }));
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load Data Analytics dashboard', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [progressBatch]);

  const activeCourse = useMemo(
    () => courses.find((c) => c.id === genForm.course_id) || courses[0],
    [courses, genForm.course_id],
  );
  const allModules = useMemo(() => activeCourse?.modules || [], [activeCourse]);
  const libraryModules = useMemo(
    () => allModules.filter((m: any) => !genForm.library || m.library === genForm.library),
    [allModules, genForm.library],
  );
  const selectedGenModule = useMemo(
    () => allModules.find((m: any) => m.id === genForm.module_id) || libraryModules[0],
    [allModules, libraryModules, genForm.module_id],
  );

  const handleTopicStatusChange = async (topicId: string, nextStatus: string) => {
    try {
      await apiRequest(`/admin/analytics/topics/${topicId}/status`, {
        method: 'PUT',
        body: JSON.stringify({ status: nextStatus }),
      });
      showToast('Topic status updated.', 'success');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to update topic status', 'error');
    }
  };

  const handleToggleModulePublish = async (mod: any) => {
    try {
      await apiRequest(`/admin/analytics/modules/${mod.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          course_id: mod.course_id,
          title: mod.title,
          library: mod.library,
          stage_number: mod.stage_number,
          sort_order: mod.sort_order,
          description: mod.description,
          is_published: !mod.is_published,
          is_archived: mod.is_archived,
          published_levels: mod.published_levels?.length ? mod.published_levels : ['learn_understand', 'guided_coding'],
        }),
      });
      showToast(mod.is_published ? 'Module locked (unpublished).' : 'Module published!', 'success');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to update module', 'error');
    }
  };

  const handleSaveTopicRegistry = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topicModal) return;
    try {
      await apiRequest(`/admin/analytics/topics/${topicModal.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          module_id: topicModal.module_id,
          lesson_id: topicModal.lesson_id,
          name: topicModal.name,
          sort_order: topicModal.sort_order || 1,
          status: topicModal.status,
          allowed_functions: String(topicModal.allowed_functions_text || '')
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
          allowed_concepts: String(topicModal.allowed_concepts_text || '')
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
          prerequisite_topic_ids: topicModal.prerequisite_topic_ids || [],
        }),
      });
      showToast('Topic concept & function registry saved.', 'success');
      setTopicModal(null);
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to save topic registry', 'error');
    }
  };

  const handleSaveLesson = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lessonModal) return;
    try {
      await apiRequest(`/admin/analytics/lessons/${lessonModal.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          module_id: lessonModal.module_id,
          title: lessonModal.title,
          sort_order: lessonModal.sort_order || 1,
          learning_objectives: lessonModal.learning_objectives || [],
          concept_what: lessonModal.concept_what || '',
          concept_why: lessonModal.concept_why || '',
          concept_when: lessonModal.concept_when || '',
          analogy: lessonModal.analogy || '',
          example_code: lessonModal.example_code || '',
          example_expected_output: lessonModal.example_expected_output || '',
          line_explanations: lessonModal.line_explanations || [],
          predict_code: lessonModal.predict_code || '',
          predict_options: lessonModal.predict_options || [],
          predict_answer: lessonModal.predict_answer || '',
          predict_explanation: lessonModal.predict_explanation || '',
          summary_takeaways: lessonModal.summary_takeaways || [],
          common_mistakes: lessonModal.common_mistakes || [],
          reference_material: lessonModal.reference_material || '',
          is_published: Boolean(lessonModal.is_published),
        }),
      });
      showToast('Lesson content updated.', 'success');
      setLessonModal(null);
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to update lesson', 'error');
    }
  };

  const handleCreateOrUpdateModule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!moduleModal) return;
    try {
      const payload = {
        course_id: moduleModal.course_id || activeCourse?.id,
        title: moduleModal.title,
        library: moduleModal.library,
        stage_number: Number(moduleModal.stage_number) || 2,
        sort_order: Number(moduleModal.sort_order) || allModules.length + 1,
        description: moduleModal.description || '',
        is_published: Boolean(moduleModal.is_published),
        is_archived: Boolean(moduleModal.is_archived),
        published_levels: moduleModal.published_levels || ['learn_understand', 'guided_coding'],
      };
      if (moduleModal.id) {
        await apiRequest(`/admin/analytics/modules/${moduleModal.id}`, { method: 'PUT', body: JSON.stringify(payload) });
      } else {
        await apiRequest('/admin/analytics/modules', { method: 'POST', body: JSON.stringify(payload) });
      }
      showToast('Module saved.', 'success');
      setModuleModal(null);
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to save module', 'error');
    }
  };

  const handleGenerateQuestions = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGenModule) {
      showToast('Select a module first.', 'error');
      return;
    }
    if (genForm.topic_ids.length === 0) {
      showToast('Select at least one Taught topic.', 'error');
      return;
    }
    setGenerating(true);
    try {
      const res = await apiRequest<any>('/admin/analytics/questions/ai-generate', {
        method: 'POST',
        body: JSON.stringify({
          course_id: activeCourse?.id,
          library: genForm.library,
          module_id: selectedGenModule.id,
          topic_ids: genForm.topic_ids,
          practice_level: genForm.practice_level,
          difficulty: genForm.difficulty,
          count: Number(genForm.count) || 5,
          question_types: genForm.question_types,
          additional_instructions: genForm.additional_instructions,
          dataset_id: genForm.dataset_id || null,
        }),
      });
      setLatestGenResult(res);
      showToast(`Generated ${res.generated_count} verified question(s) in Draft review mode.`, 'success');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'AI Question Generation failed', 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleVerifyQuestion = async (qId: string) => {
    setVerifyingId(qId);
    try {
      const res = await apiRequest<any>(`/admin/analytics/questions/${qId}/verify-solution`, { method: 'POST' });
      setVerifyOutput((prev) => ({ ...prev, [qId]: res }));
      showToast(res.verified ? 'Reference solution verified successfully.' : res.error || 'Verification failed', res.verified ? 'success' : 'error');
    } catch (err: any) {
      showToast(err.message || 'Verification failed', 'error');
    } finally {
      setVerifyingId(null);
    }
  };

  const handleRegenerateQuestion = async (qId: string) => {
    setRegeneratingId(qId);
    try {
      await apiRequest(`/admin/analytics/questions/${qId}/regenerate`, { method: 'POST' });
      showToast('Question regenerated & curriculum-checked.', 'success');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Regeneration failed', 'error');
    } finally {
      setRegeneratingId(null);
    }
  };

  const handleSaveQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!questionModal) return;
    try {
      const payload = {
        ...questionModal,
        options: typeof questionModal.options_text === 'string'
          ? questionModal.options_text.split('\n').map((s: string) => s.trim()).filter(Boolean)
          : questionModal.options || [],
        hints: typeof questionModal.hints_text === 'string'
          ? questionModal.hints_text.split('\n').map((s: string) => s.trim()).filter(Boolean)
          : questionModal.hints || [],
        test_cases: questionModal.test_cases || [],
      };
      if (questionModal.id) {
        await apiRequest(`/admin/analytics/questions/${questionModal.id}`, { method: 'PUT', body: JSON.stringify(payload) });
      } else {
        await apiRequest('/admin/analytics/questions', { method: 'POST', body: JSON.stringify(payload) });
      }
      showToast('Question saved & validated.', 'success');
      setQuestionModal(null);
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to save question', 'error');
    }
  };

  const handleDeleteQuestion = async () => {
    if (!deleteQTarget) return;
    try {
      await apiRequest(`/admin/analytics/questions/${deleteQTarget.id}`, { method: 'DELETE' });
      showToast('Question deleted.', 'success');
      setDeleteQTarget(null);
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Delete failed', 'error');
    }
  };

  const handleSavePracticeSet = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!setModal) return;
    setSavingSet(true);
    try {
      const payload = {
        title: setModal.title,
        description: setModal.description || '',
        course_id: setModal.course_id || activeCourse?.id,
        module_id: setModal.module_id || null,
        library: setModal.library || 'numpy',
        practice_level: setModal.practice_level || 'guided_coding',
        difficulty: setModal.difficulty || 'easy',
        topic_ids: setModal.topic_ids || [],
        question_ids: setModal.question_ids || [],
        status: setModal.status || 'draft',
        assign_all: Boolean(setModal.assign_all),
        batch_ids: setModal.batch_ids || [],
        student_ids: setModal.student_ids || [],
        ai_assistant_enabled: setModal.ai_assistant_enabled !== false,
        ai_reveal_solution_enabled: Boolean(setModal.ai_reveal_solution_enabled),
      };
      if (setModal.id) {
        await apiRequest(`/admin/analytics/practice-sets/${setModal.id}`, { method: 'PUT', body: JSON.stringify(payload) });
      } else {
        await apiRequest('/admin/analytics/practice-sets', { method: 'POST', body: JSON.stringify(payload) });
      }
      showToast('Practice set saved.', 'success');
      setSetModal(null);
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to save practice set', 'error');
    } finally {
      setSavingSet(false);
    }
  };

  const handleToggleSetPublish = async (ps: any) => {
    const nextPub = ps.status !== 'published';
    try {
      await apiRequest(`/admin/analytics/practice-sets/${ps.id}/publish?publish=${nextPub}`, { method: 'POST' });
      showToast(nextPub ? 'Practice set published to assigned students!' : 'Practice set moved to Draft.', 'success');
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to update practice set status', 'error');
    }
  };

  const handleUploadDataset = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (dsFile) {
        const fd = new FormData();
        fd.append('name', dsForm.name || dsFile.name);
        fd.append('category', dsForm.category);
        fd.append('difficulty', dsForm.difficulty);
        fd.append('description', dsForm.description);
        fd.append('is_published', 'true');
        fd.append('file', dsFile);
        await apiRequest('/admin/analytics/datasets/upload', { method: 'POST', body: fd });
      } else {
        await apiRequest('/admin/analytics/datasets', {
          method: 'POST',
          body: JSON.stringify({ ...dsForm, is_published: true }),
        });
      }
      showToast('Dataset added to library.', 'success');
      setUploadDatasetOpen(false);
      setDsFile(null);
      setDsForm({ name: '', filename: '', category: 'Education', difficulty: 'easy', description: '', csv_content: '' });
      await loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to upload dataset', 'error');
    }
  };

  const handleOpenStudentDetail = async (stuId: string) => {
    try {
      const detail = await apiRequest<any>(`/admin/analytics/students/${stuId}`);
      setStudentDetail(detail);
    } catch (err: any) {
      showToast(err.message || 'Failed to load student details', 'error');
    }
  };

  const filteredQuestions = useMemo(
    () =>
      questions.filter((q) => {
        if (qLibFilter && q.library !== qLibFilter) return false;
        if (qStatusFilter && q.status !== qStatusFilter) return false;
        return true;
      }),
    [questions, qLibFilter, qStatusFilter],
  );

  const navTabs: { id: AdminTab; label: string; icon: any }[] = [
    { id: 'overview', label: 'Analytics Overview', icon: BarChart3 },
    { id: 'access', label: 'Batch & Student Access', icon: ShieldCheck },
    { id: 'curriculum', label: 'Courses, Modules & Topics', icon: BookOpen },
    { id: 'generator', label: 'AI Question Generator', icon: Sparkles },
    { id: 'questions', label: `Question Bank (${questions.length})`, icon: Layers },
    { id: 'sets', label: `Practice Sets & Assign (${practiceSets.length})`, icon: FolderKanban },
    { id: 'datasets', label: `Dataset Library (${datasets.length})`, icon: FileSpreadsheet },
    { id: 'progress', label: 'Progress & Analytics', icon: Users },
    { id: 'feedback', label: `Feedback (${feedbackRows.filter((f) => f.status === 'open').length})`, icon: MessageSquareWarning },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-orange-600">
            <Database className="w-3.5 h-3.5" /> DRISHTI Data Analytics Module
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">Data Analytics Management</h1>
          <p className="text-sm text-neutral-500">
            Control taught topics, approved Python/NumPy/Pandas functions, guided AI question generation, CSV datasets, and student mastery.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setTab('generator')}
            className="inline-flex items-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-4 py-2 text-xs font-semibold shadow-sm"
          >
            <Sparkles className="w-4 h-4 text-orange-400" /> Guided Question Generator
          </button>
          <button
            type="button"
            onClick={() =>
              setSetModal({
                title: '',
                description: '',
                course_id: activeCourse?.id || '',
                module_id: selectedGenModule?.id || allModules[0]?.id || '',
                library: selectedGenModule?.library || 'numpy',
                practice_level: 'guided_coding',
                difficulty: 'easy',
                topic_ids: [],
                question_ids: [],
                status: 'draft',
                assign_all: false,
                batch_ids: [],
                student_ids: [],
                ai_assistant_enabled: true,
                ai_reveal_solution_enabled: false,
              })
            }
            className="inline-flex items-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2 text-xs font-semibold shadow-sm"
          >
            <Plus className="w-4 h-4" /> Create Practice Set
          </button>
        </div>
      </div>

      {/* Section Switcher */}
      <div className="flex flex-wrap gap-1.5 rounded-2xl border border-neutral-200 bg-white p-1.5 shadow-sm">
        {navTabs.map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition ${
                active ? 'bg-orange-600 text-white shadow-sm' : 'text-neutral-700 hover:bg-orange-50 hover:text-orange-700'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {item.label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <LoadingSpinner label="Loading Data Analytics Workspace..." />
      ) : tab === 'overview' ? (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm">
              <div className="text-xs font-bold uppercase text-neutral-500">Modules Published</div>
              <div className="mt-2 text-2xl font-bold text-neutral-900">
                {overview?.counts?.modules_published ?? 0} / {overview?.counts?.modules_total ?? 0}
              </div>
              <p className="text-xs text-neutral-500 mt-1">Only published modules reach students</p>
            </div>
            <div className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm">
              <div className="text-xs font-bold uppercase text-emerald-700">Taught Topics</div>
              <div className="mt-2 text-2xl font-bold text-emerald-700">
                {overview?.counts?.topics_taught ?? 0} / {overview?.counts?.topics_total ?? 0}
              </div>
              <p className="text-xs text-neutral-500 mt-1">Eligible for AI generation</p>
            </div>
            <div className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm">
              <div className="text-xs font-bold uppercase text-orange-600">Published Questions</div>
              <div className="mt-2 text-2xl font-bold text-orange-600">
                {overview?.counts?.questions_published ?? 0} / {overview?.counts?.questions_total ?? 0}
              </div>
              <p className="text-xs text-neutral-500 mt-1">Inside {overview?.counts?.practice_sets_published ?? 0} live practice sets</p>
            </div>
            <div className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm">
              <div className="text-xs font-bold uppercase text-neutral-500">CSV Datasets &amp; Submissions</div>
              <div className="mt-2 text-2xl font-bold text-neutral-900">
                {overview?.counts?.datasets_total ?? 0} datasets • {overview?.counts?.submissions_total ?? 0} subs
              </div>
              <p className="text-xs text-neutral-500 mt-1">{overview?.counts?.open_feedback ?? 0} open feedback items</p>
            </div>
          </div>

          <div className="rounded-2xl border border-orange-200 bg-gradient-to-r from-orange-50 via-white to-amber-50/40 p-6 space-y-3">
            <h2 className="text-base font-bold text-neutral-900">Instructor Safety &amp; Curriculum Control Workflow</h2>
            <div className="grid sm:grid-cols-4 gap-3 text-xs">
              <button type="button" onClick={() => setTab('curriculum')} className="rounded-xl border border-orange-200 bg-white p-3.5 text-left hover:border-orange-400 transition">
                <div className="font-bold text-orange-700">1. Mark Topics Taught</div>
                <p className="text-neutral-600 mt-1">Unlock only concepts and functions covered in class today.</p>
              </button>
              <button type="button" onClick={() => setTab('generator')} className="rounded-xl border border-orange-200 bg-white p-3.5 text-left hover:border-orange-400 transition">
                <div className="font-bold text-orange-700">2. Generate &amp; Validate</div>
                <p className="text-neutral-600 mt-1">AST guardrail blocks untaught Pandas/split/groupby automatically.</p>
              </button>
              <button type="button" onClick={() => setTab('sets')} className="rounded-xl border border-orange-200 bg-white p-3.5 text-left hover:border-orange-400 transition">
                <div className="font-bold text-orange-700">3. Assign &amp; Publish Sets</div>
                <p className="text-neutral-600 mt-1">Target specific batches or students without exposing drafts.</p>
              </button>
              <button type="button" onClick={() => setTab('progress')} className="rounded-xl border border-orange-200 bg-white p-3.5 text-left hover:border-orange-400 transition">
                <div className="font-bold text-orange-700">4. Track Batch Mastery</div>
                <p className="text-neutral-600 mt-1">Spot struggling topics &amp; export CSV performance reports.</p>
              </button>
            </div>
          </div>

          {accessOverview?.summary && (
            <div className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="text-xs font-bold uppercase text-orange-600">Batch-Wise Visibility Control</div>
                <div className="text-sm font-bold text-neutral-900">
                  {accessOverview.summary.enabled_batches} of {accessOverview.summary.total_batches} batches enabled •{' '}
                  {accessOverview.summary.total_eligible_students} eligible students
                </div>
                <p className="text-xs text-neutral-500">
                  {accessOverview.summary.not_started_batches} batch(es) not started •{' '}
                  {accessOverview.summary.individually_granted_students} granted •{' '}
                  {accessOverview.summary.individually_restricted_students} restricted
                </p>
              </div>
              <button
                type="button"
                onClick={() => setTab('access')}
                className="inline-flex items-center gap-2 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-4 py-2 text-xs font-semibold"
              >
                <ShieldCheck className="w-4 h-4 text-orange-400" /> Manage Batch &amp; Student Access
              </button>
            </div>
          )}
        </div>
      ) : tab === 'access' ? (
        <div className="space-y-6">
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="rounded-2xl border border-neutral-200 bg-white p-4">
              <div className="text-[11px] font-bold uppercase text-neutral-500">Total Batches</div>
              <div className="mt-1 text-2xl font-bold text-neutral-900">{accessOverview?.summary?.total_batches ?? batches.length}</div>
            </div>
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4">
              <div className="text-[11px] font-bold uppercase text-emerald-700">DA Enabled</div>
              <div className="mt-1 text-2xl font-bold text-emerald-700">{accessOverview?.summary?.enabled_batches ?? 0}</div>
            </div>
            <div className="rounded-2xl border border-neutral-200 bg-white p-4">
              <div className="text-[11px] font-bold uppercase text-neutral-500">Not Started</div>
              <div className="mt-1 text-2xl font-bold text-neutral-700">{accessOverview?.summary?.not_started_batches ?? 0}</div>
            </div>
            <div className="rounded-2xl border border-orange-200 bg-orange-50/50 p-4">
              <div className="text-[11px] font-bold uppercase text-orange-700">Eligible Students</div>
              <div className="mt-1 text-2xl font-bold text-orange-600">{accessOverview?.summary?.total_eligible_students ?? 0}</div>
            </div>
            <div className="rounded-2xl border border-sky-200 bg-sky-50/40 p-4">
              <div className="text-[11px] font-bold uppercase text-sky-700">Indiv. Granted</div>
              <div className="mt-1 text-2xl font-bold text-sky-700">{accessOverview?.summary?.individually_granted_students ?? 0}</div>
            </div>
            <div className="rounded-2xl border border-rose-200 bg-rose-50/40 p-4">
              <div className="text-[11px] font-bold uppercase text-rose-700">Indiv. Restricted</div>
              <div className="mt-1 text-2xl font-bold text-rose-700">{accessOverview?.summary?.individually_restricted_students ?? 0}</div>
            </div>
          </div>

          <div className="rounded-2xl border border-neutral-200 bg-white shadow-sm overflow-hidden">
            <div className="px-5 py-3.5 border-b border-neutral-200">
              <h2 className="text-sm font-bold text-neutral-900">Batch-Wise Data Analytics Access Report</h2>
              <p className="text-xs text-neutral-500">Students in disabled batches do not see the Data Analytics Practice tab or dashboard modules.</p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-neutral-50 text-neutral-600">
                  <tr>
                    <th className="text-left px-4 py-2.5">Batch</th>
                    <th className="text-left px-4 py-2.5">Data Analytics Access</th>
                    <th className="text-left px-4 py-2.5">Status</th>
                    <th className="text-left px-4 py-2.5">Enabled Libraries</th>
                    <th className="text-left px-4 py-2.5">Eligible Students</th>
                    <th className="px-4 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-100">
                  {(accessOverview?.batches || []).map((br: any) => (
                    <tr key={br.batch_id} className="hover:bg-orange-50/20">
                      <td className="px-4 py-3 font-bold text-neutral-900">
                        {br.batch_name}
                        <span className="block text-[11px] font-normal text-neutral-500">{br.course_name}</span>
                      </td>
                      <td className="px-4 py-3">
                        <span className={`px-2.5 py-0.5 rounded-full font-bold ${br.is_enabled ? 'bg-emerald-100 text-emerald-700' : 'bg-neutral-200 text-neutral-700'}`}>
                          {br.is_enabled ? 'Enabled' : 'Disabled'}
                        </span>
                      </td>
                      <td className="px-4 py-3 capitalize font-semibold text-neutral-700">
                        {String(br.learning_status || 'not_started').replace(/_/g, ' ')}
                      </td>
                      <td className="px-4 py-3">
                        {br.is_enabled && (br.enabled_libraries || []).length > 0 ? (
                          <div className="flex flex-wrap gap-1">
                            {br.enabled_libraries.map((lib: string) => (
                              <span key={lib} className="px-2 py-0.5 rounded bg-orange-50 text-orange-800 font-bold uppercase text-[10px]">
                                {lib.replace('_', ' ')}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-neutral-400">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 font-semibold">
                        {br.eligible_students} / {br.total_students}
                        {(br.restricted_students > 0 || br.granted_students > 0) && (
                          <span className="block text-[10px] text-neutral-500">
                            +{br.granted_students} granted / -{br.restricted_students} restricted
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => setAccessModalBatch({ id: br.batch_id, name: br.batch_name })}
                          className="rounded-lg bg-orange-600 hover:bg-orange-700 text-white px-3 py-1.5 font-semibold"
                        >
                          Configure Permissions
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid lg:grid-cols-12 gap-5">
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!overrideForm.student_id) {
                  showToast('Select a student first.', 'error');
                  return;
                }
                setSavingOverride(true);
                try {
                  await apiRequest(`/admin/analytics/students/${overrideForm.student_id}/access`, {
                    method: 'PUT',
                    body: JSON.stringify(overrideForm),
                  });
                  showToast('Individual student access override saved.', 'success');
                  setOverrideForm((f) => ({ ...f, student_id: '', reason: '' }));
                  await loadAll();
                } catch (err: any) {
                  showToast(err.message || 'Failed to save student override', 'error');
                } finally {
                  setSavingOverride(false);
                }
              }}
              className="lg:col-span-5 rounded-2xl border border-neutral-200 bg-white p-5 space-y-3 text-xs"
            >
              <h3 className="text-sm font-bold text-neutral-900">Set Individual Student Override</h3>
              <p className="text-neutral-500">
                1. Explicit restriction overrides batch access. 2. Explicit grant unlocks access even if student&apos;s batch is disabled.
              </p>
              <div>
                <label className="block font-bold mb-1">Student</label>
                <select
                  required
                  value={overrideForm.student_id}
                  onChange={(e) => setOverrideForm({ ...overrideForm, student_id: e.target.value })}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2"
                >
                  <option value="">-- Select Student --</option>
                  {students.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.full_name} ({s.student_code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Permission Mode</label>
                <select
                  value={overrideForm.override_mode}
                  onChange={(e) => setOverrideForm({ ...overrideForm, override_mode: e.target.value as any })}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2"
                >
                  <option value="grant">Explicitly Grant Access</option>
                  <option value="restrict">Explicitly Restrict / Revoke Access</option>
                  <option value="inherit">Reset to Batch Default (Inherit)</option>
                </select>
              </div>
              {overrideForm.override_mode === 'grant' && (
                <div>
                  <label className="block font-bold mb-1">Granted Libraries</label>
                  <div className="grid grid-cols-2 gap-1.5">
                    {['python_foundation', 'numpy', 'pandas', 'matplotlib', 'seaborn'].map((lib) => (
                      <label key={lib} className="flex items-center gap-1.5 rounded-lg border border-neutral-200 px-2 py-1.5 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={overrideForm.enabled_libraries.includes(lib)}
                          onChange={() =>
                            setOverrideForm((prev) => ({
                              ...prev,
                              enabled_libraries: prev.enabled_libraries.includes(lib)
                                ? prev.enabled_libraries.filter((x) => x !== lib)
                                : [...prev.enabled_libraries, lib],
                            }))
                          }
                        />
                        <span className="uppercase text-[10px] font-bold">{lib.replace('_', ' ')}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}
              <div>
                <label className="block font-bold mb-1">Reason (Optional)</label>
                <input
                  value={overrideForm.reason}
                  onChange={(e) => setOverrideForm({ ...overrideForm, reason: e.target.value })}
                  placeholder="e.g. Fast-track learner / temporary restriction"
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2"
                />
              </div>
              <button
                type="submit"
                disabled={savingOverride}
                className="w-full rounded-xl bg-orange-600 hover:bg-orange-700 text-white py-2 font-semibold"
              >
                {savingOverride ? 'Saving Override...' : 'Save Student Override'}
              </button>
            </form>

            <div className="lg:col-span-7 rounded-2xl border border-neutral-200 bg-white overflow-hidden">
              <div className="px-5 py-3.5 border-b border-neutral-200 font-bold text-sm text-neutral-900">
                Active Student Overrides ({(accessOverview?.student_overrides || []).length})
              </div>
              {(accessOverview?.student_overrides || []).length === 0 ? (
                <div className="p-8 text-center text-xs text-neutral-500">
                  No individual student overrides active. All students follow their batch permissions.
                </div>
              ) : (
                <div className="divide-y divide-neutral-100">
                  {accessOverview.student_overrides.map((ov: any) => (
                    <div key={ov.student_id} className="px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div>
                        <span className="font-bold text-neutral-900">{ov.full_name}</span>{' '}
                        <span className="font-mono text-neutral-500">({ov.student_code})</span>
                        <div className="text-[11px] text-neutral-500">
                          Batches: {(ov.batches || []).map((b: any) => b.name).join(', ') || 'None'}
                          {ov.reason ? ` • ${ov.reason}` : ''}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <span
                          className={`px-2.5 py-0.5 rounded-full font-bold uppercase text-[10px] ${
                            ov.override_mode === 'grant' ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'
                          }`}
                        >
                          {ov.override_mode === 'grant' ? 'Granted' : 'Restricted'}
                        </span>
                        <button
                          type="button"
                          onClick={() =>
                            apiRequest(`/admin/analytics/students/${ov.student_id}/access`, {
                              method: 'PUT',
                              body: JSON.stringify({ override_mode: 'inherit' }),
                            }).then(() => loadAll())
                          }
                          className="rounded-lg border border-neutral-200 px-2.5 py-1 font-semibold hover:bg-neutral-50"
                        >
                          Reset to Batch
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      ) : tab === 'curriculum' ? (
        <div className="space-y-4">
          {courses.map((course) => (
            <div key={course.id} className="rounded-2xl border border-neutral-200 bg-white shadow-sm overflow-hidden">
              <div className="px-5 py-4 bg-neutral-900 text-white flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-bold uppercase text-orange-400">Structured Course Roadmap</div>
                  <h2 className="text-lg font-bold">{course.title}</h2>
                  <p className="text-xs text-neutral-300 mt-0.5">{course.description}</p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    setModuleModal({
                      course_id: course.id,
                      title: '',
                      library: 'numpy',
                      stage_number: 2,
                      sort_order: (course.modules?.length || 0) + 1,
                      description: '',
                      is_published: false,
                      published_levels: ['learn_understand', 'guided_coding'],
                    })
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 px-3.5 py-2 text-xs font-semibold text-white"
                >
                  <Plus className="w-3.5 h-3.5" /> Add Module
                </button>
              </div>

              <div className="divide-y divide-neutral-200">
                {(course.modules || []).map((mod: any) => {
                  const isOpen = !!expandedModules[mod.id];
                  return (
                    <div key={mod.id} className="bg-white">
                      <div className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-orange-50/20">
                        <button
                          type="button"
                          onClick={() => setExpandedModules((p) => ({ ...p, [mod.id]: !p[mod.id] }))}
                          className="flex items-center gap-2.5 text-left min-w-0 flex-1"
                        >
                          {isOpen ? <ChevronDown className="w-4 h-4 text-neutral-500" /> : <ChevronRight className="w-4 h-4 text-neutral-500" />}
                          <span className="px-2 py-0.5 rounded-md bg-orange-100 text-orange-800 text-[11px] font-bold uppercase">
                            Stage {mod.stage_number} • {mod.library}
                          </span>
                          <span className="text-sm font-bold text-neutral-900">{mod.title}</span>
                          <span
                            className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
                              mod.is_published ? 'bg-emerald-100 text-emerald-700' : 'bg-neutral-200 text-neutral-700'
                            }`}
                          >
                            {mod.is_published ? 'Published' : 'Locked / Draft'}
                          </span>
                        </button>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleToggleModulePublish(mod)}
                            className={`inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold ${
                              mod.is_published
                                ? 'border border-amber-300 bg-amber-50 text-amber-800'
                                : 'bg-emerald-600 text-white'
                            }`}
                          >
                            {mod.is_published ? <Lock className="w-3.5 h-3.5" /> : <Send className="w-3.5 h-3.5" />}
                            {mod.is_published ? 'Lock Module' : 'Publish Module'}
                          </button>
                          <button
                            type="button"
                            onClick={() => setModuleModal(mod)}
                            className="rounded-xl border border-neutral-200 px-2.5 py-1.5 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
                          >
                            Edit
                          </button>
                        </div>
                      </div>

                      {isOpen && (
                        <div className="px-6 pb-5 pt-2 bg-neutral-50/70 space-y-4 border-t border-neutral-100">
                          {/* Lessons */}
                          <div className="space-y-2">
                            <div className="text-xs font-bold uppercase text-neutral-500">Lessons (Understand • Example • Predict • Summary)</div>
                            {(mod.lessons || []).map((les: any) => (
                              <div key={les.id} className="rounded-xl border border-neutral-200 bg-white p-3.5 flex flex-wrap items-center justify-between gap-2">
                                <div>
                                  <div className="font-bold text-sm text-neutral-900">{les.title}</div>
                                  <div className="text-xs text-neutral-500 line-clamp-1">{les.concept_what}</div>
                                </div>
                                <button
                                  type="button"
                                  onClick={() => setLessonModal(les)}
                                  className="inline-flex items-center gap-1 rounded-lg border border-orange-200 bg-orange-50 px-2.5 py-1 text-xs font-semibold text-orange-700"
                                >
                                  <Edit3 className="w-3.5 h-3.5" /> Edit Lesson Content
                                </button>
                              </div>
                            ))}
                          </div>

                          {/* Topics & Function Registry */}
                          <div className="space-y-2">
                            <div className="text-xs font-bold uppercase text-neutral-500">Topics, Taught Control &amp; Approved Functions Registry</div>
                            <div className="grid gap-2">
                              {(mod.topics || []).map((t: any) => (
                                <div key={t.id} className="rounded-xl border border-neutral-200 bg-white p-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                                  <div className="space-y-1">
                                    <div className="font-bold text-sm text-neutral-900">{t.name}</div>
                                    <div className="flex flex-wrap gap-1.5">
                                      {(t.allowed_functions || []).map((fn: string) => (
                                        <span key={fn} className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-mono text-[11px]">
                                          {fn}
                                        </span>
                                      ))}
                                    </div>
                                  </div>
                                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                                    <select
                                      value={t.status}
                                      onChange={(e) => handleTopicStatusChange(t.id, e.target.value)}
                                      aria-label={`Status for ${t.name}`}
                                      className="rounded-xl border border-neutral-300 bg-white px-3 py-1.5 text-xs font-semibold text-neutral-800 outline-none focus:border-orange-500"
                                    >
                                      {TOPIC_STATUS_OPTIONS.map((opt) => (
                                        <option key={opt.value} value={opt.value}>
                                          {opt.label}
                                        </option>
                                      ))}
                                    </select>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setTopicModal({
                                          ...t,
                                          allowed_functions_text: (t.allowed_functions || []).join(', '),
                                          allowed_concepts_text: (t.allowed_concepts || []).join(', '),
                                        })
                                      }
                                      className="rounded-xl border border-neutral-200 hover:bg-neutral-50 px-3 py-1.5 text-xs font-semibold text-neutral-700"
                                    >
                                      Allowed Functions
                                    </button>
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      ) : tab === 'generator' ? (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
          <form onSubmit={handleGenerateQuestions} className="xl:col-span-2 rounded-2xl border border-neutral-200 bg-white p-6 shadow-sm space-y-5">
            <div>
              <h2 className="text-lg font-bold text-neutral-900">Guided Curriculum-Aware Question Generator</h2>
              <p className="text-xs text-neutral-500 mt-0.5">
                Only topics explicitly marked <strong>Taught</strong> or <strong>Available for Practice</strong> can be selected. Untaught libraries/functions are automatically blocked.
              </p>
            </div>

            <div className="grid sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-bold text-neutral-700 mb-1">1. Course</label>
                <select
                  value={genForm.course_id}
                  onChange={(e) => setGenForm({ ...genForm, course_id: e.target.value })}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-xs font-semibold"
                >
                  {courses.map((c) => (
                    <option key={c.id} value={c.id}>{c.title}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-neutral-700 mb-1">2. Library</label>
                <select
                  value={genForm.library}
                  onChange={(e) => {
                    const nextLib = e.target.value;
                    const firstMod = allModules.find((m: any) => m.library === nextLib);
                    setGenForm({ ...genForm, library: nextLib, module_id: firstMod?.id || '', topic_ids: [] });
                  }}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-xs font-semibold"
                >
                  {(overview?.metadata?.libraries || []).map((l: any) => (
                    <option key={l.id} value={l.id}>{l.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-neutral-700 mb-1">3. Module</label>
                <select
                  value={selectedGenModule?.id || ''}
                  onChange={(e) => setGenForm({ ...genForm, module_id: e.target.value, topic_ids: [] })}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-xs font-semibold"
                >
                  {(libraryModules.length ? libraryModules : allModules).map((m: any) => (
                    <option key={m.id} value={m.id}>{m.title}</option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="text-xs font-bold text-neutral-700">4. Select Taught Topics Only</label>
                <button type="button" onClick={() => setTab('curriculum')} className="text-xs font-semibold text-orange-600 hover:underline">
                  Manage Taught Topics →
                </button>
              </div>
              <div className="grid sm:grid-cols-2 gap-2 rounded-xl border border-neutral-200 bg-neutral-50 p-3">
                {(selectedGenModule?.topics || []).map((t: any) => {
                  const eligible = t.status === 'taught' || t.status === 'available_for_practice';
                  const checked = genForm.topic_ids.includes(t.id);
                  return (
                    <label
                      key={t.id}
                      className={`flex items-start gap-2.5 rounded-xl border p-2.5 text-xs ${
                        eligible ? 'bg-white border-neutral-200 cursor-pointer hover:border-orange-300' : 'bg-neutral-100 border-neutral-200 opacity-60 cursor-not-allowed'
                      }`}
                    >
                      <input
                        type="checkbox"
                        disabled={!eligible}
                        checked={checked}
                        onChange={() =>
                          setGenForm((f) => ({
                            ...f,
                            topic_ids: checked ? f.topic_ids.filter((id) => id !== t.id) : [...f.topic_ids, t.id],
                          }))
                        }
                        className="mt-0.5 accent-orange-600"
                      />
                      <div>
                        <div className="font-bold text-neutral-900">{t.name}</div>
                        <div className="text-[11px] text-neutral-500">
                          {eligible ? `Allowed: ${(t.allowed_functions || []).join(', ')}` : `Locked (${t.status.replace(/_/g, ' ')})`}
                        </div>
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="grid sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-bold text-neutral-700 mb-1">5. Practice Level</label>
                <select
                  value={genForm.practice_level}
                  onChange={(e) => setGenForm({ ...genForm, practice_level: e.target.value })}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-xs font-semibold"
                >
                  {LEVEL_OPTIONS.map((lv) => (
                    <option key={lv.id} value={lv.id}>{lv.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-neutral-700 mb-1">6. Difficulty</label>
                <select
                  value={genForm.difficulty}
                  onChange={(e) => setGenForm({ ...genForm, difficulty: e.target.value })}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-xs font-semibold"
                >
                  <option value="easy">Easy (1 basic concept)</option>
                  <option value="medium">Medium (2-3 taught concepts)</option>
                  <option value="hard">Hard (Multi-step taught concepts)</option>
                  <option value="mixed">Mixed</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-neutral-700 mb-1">7. Number of Questions</label>
                <div className="flex gap-1.5">
                  {[5, 10, 15, 20].map((n) => (
                    <button
                      key={n}
                      type="button"
                      onClick={() => setGenForm({ ...genForm, count: n })}
                      className={`px-2.5 py-2 rounded-xl text-xs font-bold border ${
                        genForm.count === n ? 'bg-orange-600 text-white border-orange-600' : 'bg-white border-neutral-300 text-neutral-700'
                      }`}
                    >
                      {n}
                    </button>
                  ))}
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={genForm.count}
                    onChange={(e) => setGenForm({ ...genForm, count: Number(e.target.value) })}
                    className="w-16 rounded-xl border border-neutral-300 px-2 py-1.5 text-xs font-bold text-center"
                  />
                </div>
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-bold text-neutral-700 mb-1">Question Types</label>
                <div className="flex flex-wrap gap-1.5">
                  {QUESTION_TYPE_OPTIONS.map((qt) => {
                    const active = genForm.question_types.includes(qt.id);
                    return (
                      <button
                        key={qt.id}
                        type="button"
                        onClick={() =>
                          setGenForm((f) => ({
                            ...f,
                            question_types: active
                              ? f.question_types.filter((x) => x !== qt.id)
                              : [...f.question_types, qt.id],
                          }))
                        }
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border ${
                          active ? 'bg-orange-600 text-white border-orange-600' : 'bg-white border-neutral-300 text-neutral-700'
                        }`}
                      >
                        {qt.label}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div>
                <label className="block text-xs font-bold text-neutral-700 mb-1">Attach CSV Dataset (Optional)</label>
                <select
                  value={genForm.dataset_id}
                  onChange={(e) => setGenForm({ ...genForm, dataset_id: e.target.value })}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-xs font-semibold"
                >
                  <option value="">-- No CSV Dataset --</option>
                  {datasets.map((d) => (
                    <option key={d.id} value={d.id}>{d.name} ({d.filename})</option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-neutral-700 mb-1">8. Additional Instructor Note (Optional)</label>
              <textarea
                rows={2}
                value={genForm.additional_instructions}
                onChange={(e) => setGenForm({ ...genForm, additional_instructions: e.target.value })}
                placeholder="e.g. Generate questions using only array creation and basic indexing. Keep suitable for absolute beginners."
                className="w-full rounded-xl border border-neutral-300 px-3 py-2 text-xs"
              />
            </div>

            <button
              type="submit"
              disabled={generating || genForm.topic_ids.length === 0}
              className="inline-flex items-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-5 py-2.5 text-sm font-semibold shadow-sm disabled:opacity-50"
            >
              <Sparkles className="w-4 h-4" />
              {generating ? 'Generating & Validating...' : '9. Generate & Validate Questions (Draft Mode)'}
            </button>

            {latestGenResult && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs space-y-2">
                <div className="font-bold text-emerald-900">
                  Generated {latestGenResult.generated_count} validated question(s) via {latestGenResult.provider_used} ({latestGenResult.model_used}) — Saved as Drafts for Review
                </div>
                {latestGenResult.rejected_count > 0 && (
                  <div className="text-amber-800">
                    Blocked {latestGenResult.rejected_count} out-of-curriculum item(s):
                    {(latestGenResult.rejected || []).map((r: any, i: number) => (
                      <div key={i}>• {r.title}: {r.reason}</div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </form>

          {/* Generation Audit Log */}
          <div className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm space-y-3">
            <h3 className="text-sm font-bold text-neutral-900">Recent AI Generation Logs</h3>
            <div className="space-y-2 max-h-[540px] overflow-y-auto">
              {genLogs.length === 0 ? (
                <p className="text-xs text-neutral-500">No generation history yet.</p>
              ) : (
                genLogs.map((g) => (
                  <div key={g.id} className="rounded-xl border border-neutral-200 p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-neutral-900 uppercase">{g.library} • {g.difficulty}</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${g.status === 'completed' ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'}`}>
                        {g.status}
                      </span>
                    </div>
                    <div className="text-neutral-600">Accepted: {g.generated_count}/{g.requested_count} • Rejected: {g.rejected_count}</div>
                    <div className="text-[11px] text-neutral-400">{g.provider_used} • {g.model_used}</div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      ) : tab === 'questions' ? (
        <div className="space-y-4">
          <div className="rounded-2xl border border-neutral-200 bg-white p-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              <select value={qLibFilter} onChange={(e) => setQLibFilter(e.target.value)} className="rounded-xl border border-neutral-200 px-3 py-1.5 text-xs font-semibold">
                <option value="">All Libraries</option>
                {(overview?.metadata?.libraries || []).map((l: any) => (
                  <option key={l.id} value={l.id}>{l.label}</option>
                ))}
              </select>
              <select value={qStatusFilter} onChange={(e) => setQStatusFilter(e.target.value)} className="rounded-xl border border-neutral-200 px-3 py-1.5 text-xs font-semibold">
                <option value="">All Status</option>
                <option value="published">Published</option>
                <option value="draft">Draft</option>
              </select>
            </div>
            <button
              type="button"
              onClick={() => {
                const defaultMod = allModules.find((m: any) => m.library === (qLibFilter || 'numpy')) || allModules[0];
                const defaultTopic = defaultMod?.topics?.[0];
                setQuestionModal({
                  course_id: activeCourse?.id || '',
                  module_id: defaultMod?.id || '',
                  topic_id: defaultTopic?.id || '',
                  library: defaultMod?.library || 'numpy',
                  topic_name: defaultTopic?.name || 'Array Creation',
                  practice_level: 'guided_coding',
                  question_type: 'guided_coding',
                  difficulty: 'easy',
                  title: '',
                  question_text: '',
                  starter_code: defaultMod?.library === 'pandas' ? 'import pandas as pd\n# Write your code here\n' : 'import numpy as np\n# Write your code here\n',
                  reference_solution: '',
                  options_text: '',
                  correct_answer: '',
                  hints_text: '',
                  eval_mode: 'whitespace',
                  test_cases: [{ input_data: '', expected_output: '', is_hidden: false }],
                  status: 'draft',
                  is_approved: false,
                });
              }}
              className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-3.5 py-2 text-xs font-semibold"
            >
              <Plus className="w-3.5 h-3.5" /> Add Manual Question
            </button>
          </div>

          {filteredQuestions.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-10 text-center text-sm text-neutral-500">
              No questions in the Data Analytics bank yet. Use the Guided AI Question Generator or Add Manual Question.
            </div>
          ) : (
            <div className="space-y-3">
              {filteredQuestions.map((q) => (
                <div key={q.id} className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm space-y-3">
                  <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                        <span className={`px-2 py-0.5 rounded-full font-bold uppercase ${q.status === 'published' ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-800'}`}>
                          {q.status}
                        </span>
                        <span className="px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 font-semibold">{q.library} • {q.topic_name}</span>
                        <span className="px-2 py-0.5 rounded-full bg-neutral-100 text-neutral-700 font-semibold capitalize">{q.question_type.replace(/_/g, ' ')} • {q.difficulty}</span>
                        <span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 font-semibold inline-flex items-center gap-1">
                          <ShieldCheck className="w-3 h-3" /> {q.curriculum_validation_status}
                        </span>
                        {q.dataset_filename && (
                          <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-semibold">CSV: {q.dataset_filename}</span>
                        )}
                      </div>
                      <h3 className="text-base font-bold text-neutral-900">{q.title}</h3>
                      <p className="text-xs text-neutral-600 line-clamp-2">{q.question_text}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        disabled={verifyingId === q.id}
                        onClick={() => handleVerifyQuestion(q.id)}
                        className="inline-flex items-center gap-1 rounded-xl border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 px-3 py-1.5 text-xs font-semibold text-emerald-800"
                      >
                        <Play className="w-3.5 h-3.5" /> {verifyingId === q.id ? 'Running...' : 'Run & Verify Solution'}
                      </button>
                      <button
                        type="button"
                        disabled={regeneratingId === q.id}
                        onClick={() => handleRegenerateQuestion(q.id)}
                        className="inline-flex items-center gap-1 rounded-xl border border-orange-200 text-orange-700 hover:bg-orange-50 px-3 py-1.5 text-xs font-semibold"
                      >
                        <RefreshCw className={`w-3.5 h-3.5 ${regeneratingId === q.id ? 'animate-spin' : ''}`} /> Regenerate
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setQuestionModal({
                            ...q,
                            options_text: (q.options || []).join('\n'),
                            hints_text: (q.hints || []).join('\n'),
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 px-3 py-1.5 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
                      >
                        <Edit3 className="w-3.5 h-3.5" /> Preview / Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteQTarget(q)}
                        className="inline-flex items-center gap-1 rounded-xl border border-rose-200 text-rose-700 hover:bg-rose-600 hover:text-white px-2.5 py-1.5 text-xs font-semibold transition"
                      >
                        <Trash2 className="w-3.5 h-3.5" /> Delete
                      </button>
                    </div>
                  </div>
                  {verifyOutput[q.id] && (
                    <div className={`rounded-xl border p-3 text-xs ${verifyOutput[q.id].verified ? 'border-emerald-200 bg-emerald-50/70' : 'border-rose-200 bg-rose-50'}`}>
                      <div className="font-bold">
                        {verifyOutput[q.id].verified ? 'Verified Output:' : `Verification Error: ${verifyOutput[q.id].error}`}
                      </div>
                      {verifyOutput[q.id].stdout && (
                        <pre className="mt-1 font-mono bg-neutral-900 text-emerald-300 rounded-lg p-2 overflow-x-auto">{verifyOutput[q.id].stdout}</pre>
                      )}
                      {verifyOutput[q.id].charts?.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-2">
                          {verifyOutput[q.id].charts.map((src: string, idx: number) => (
                            <img key={idx} src={src} alt="Verified Chart" className="max-h-44 rounded-lg border border-neutral-200 bg-white" />
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ) : tab === 'sets' ? (
        <div className="space-y-4">
          {practiceSets.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-10 text-center text-sm text-neutral-500">
              No Practice Sets created yet. Click <strong>Create Practice Set</strong> to group questions, assign batches/students, and publish.
            </div>
          ) : (
            practiceSets.map((ps) => (
              <div key={ps.id} className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className={`px-2.5 py-0.5 rounded-full font-bold uppercase ${ps.status === 'published' ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-800'}`}>
                      {ps.status}
                    </span>
                    <span className="px-2.5 py-0.5 rounded-full bg-orange-50 text-orange-700 font-semibold">{ps.library} • {ps.practice_level.replace(/_/g, ' ')}</span>
                    <span className="text-neutral-500">{ps.questions_count} question(s) • {ps.eligible_students} eligible students</span>
                  </div>
                  <h3 className="text-base font-bold text-neutral-900">{ps.title}</h3>
                  <p className="text-xs text-neutral-600">{ps.description}</p>
                  <div className="text-xs text-neutral-500 inline-flex items-center gap-1.5">
                    {ps.assign_all ? <Globe className="w-3.5 h-3.5 text-orange-600" /> : <Users className="w-3.5 h-3.5 text-orange-600" />}
                    {ps.assign_all ? 'Assigned to All Active Students' : ps.batch_names?.length ? `Batches: ${ps.batch_names.join(', ')}` : `${ps.student_ids?.length || 0} student(s)`}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleToggleSetPublish(ps)}
                    className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold ${
                      ps.status === 'published' ? 'border border-amber-300 bg-amber-50 text-amber-900' : 'bg-emerald-600 text-white'
                    }`}
                  >
                    {ps.status === 'published' ? <Lock className="w-3.5 h-3.5" /> : <Send className="w-3.5 h-3.5" />}
                    {ps.status === 'published' ? 'Unpublish' : 'Publish Set'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setSetModal(ps)}
                    className="inline-flex items-center gap-1 rounded-xl border border-neutral-200 px-3 py-2 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
                  >
                    <Edit3 className="w-3.5 h-3.5" /> Edit / Assign Questions
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      ) : tab === 'datasets' ? (
        <div className="space-y-4">
          <div className="flex justify-between items-center">
            <p className="text-xs text-neutral-600">
              Synthetic CSV datasets ready for Pandas, Data Cleaning, Matplotlib, and Seaborn exercises. Attached automatically inside student execution.
            </p>
            <button
              type="button"
              onClick={() => setUploadDatasetOpen(true)}
              className="inline-flex items-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2 text-xs font-semibold"
            >
              <Upload className="w-3.5 h-3.5" /> Upload CSV Dataset
            </button>
          </div>
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
            {datasets.map((d) => (
              <div key={d.id} className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm flex flex-col justify-between gap-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="px-2 py-0.5 rounded-md bg-orange-50 text-orange-700 font-mono text-[11px] font-bold">{d.filename}</span>
                    <span className="text-[11px] font-semibold capitalize text-neutral-500">{d.category} • {d.difficulty}</span>
                  </div>
                  <h3 className="font-bold text-neutral-900">{d.name}</h3>
                  <p className="text-xs text-neutral-600 line-clamp-2">{d.description}</p>
                  <div className="text-xs text-neutral-500">{d.row_count} rows • {d.column_count} columns • {Math.max(1, Math.round((d.file_size_bytes || 0) / 1024))} KB</div>
                </div>
                <button
                  type="button"
                  onClick={() => setDatasetPreview(d)}
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-neutral-200 hover:bg-orange-50 hover:border-orange-300 px-3 py-2 text-xs font-semibold text-neutral-800"
                >
                  <Eye className="w-3.5 h-3.5 text-orange-600" /> Preview Columns &amp; Sample Rows
                </button>
              </div>
            ))}
          </div>
        </div>
      ) : tab === 'progress' ? (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-neutral-200 bg-white p-4">
            <div className="flex items-center gap-3">
              <select
                value={progressBatch}
                onChange={(e) => setProgressBatch(e.target.value)}
                className="rounded-xl border border-neutral-300 px-3 py-2 text-xs font-semibold"
              >
                <option value="">All Batches</option>
                {batches.map((b) => (
                  <option key={b.id} value={b.id}>{b.name}</option>
                ))}
              </select>
              <span className="text-xs text-neutral-600">
                Avg Accuracy: <strong>{progress?.summary?.average_accuracy_pct ?? 0}%</strong> • Needing Assistance: <strong>{progress?.summary?.students_needing_assistance ?? 0}</strong>
              </span>
            </div>
            <button
              type="button"
              onClick={() =>
                downloadFileWithAuth(
                  `/admin/analytics/reports/export${progressBatch ? `?batch_id=${progressBatch}` : ''}`,
                  'DRISHTI_Data_Analytics_Progress.csv',
                ).catch((e) => showToast(e.message || 'Export failed', 'error'))
              }
              className="inline-flex items-center gap-1.5 rounded-xl bg-neutral-900 hover:bg-neutral-800 text-white px-4 py-2 text-xs font-semibold"
            >
              <Download className="w-3.5 h-3.5" /> Export CSV Report
            </button>
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <div className="rounded-2xl border border-neutral-200 bg-white p-5 space-y-3">
              <h3 className="text-sm font-bold text-neutral-900">Topic-wise Performance</h3>
              {(progress?.topic_performance || []).length === 0 ? (
                <p className="text-xs text-neutral-500">No submissions recorded yet.</p>
              ) : (
                progress.topic_performance.map((tp: any) => (
                  <div key={tp.topic} className="space-y-1 text-xs">
                    <div className="flex justify-between font-semibold">
                      <span>{tp.topic}</span>
                      <span>{tp.accuracy_pct}% ({tp.correct}/{tp.submissions})</span>
                    </div>
                    <div className="h-2 rounded-full bg-neutral-100 overflow-hidden">
                      <div className="h-full bg-orange-600 rounded-full" style={{ width: `${tp.accuracy_pct}%` }} />
                    </div>
                  </div>
                ))
              )}
            </div>

            <div className="rounded-2xl border border-neutral-200 bg-white p-5 space-y-3">
              <h3 className="text-sm font-bold text-neutral-900">Batch Comparison</h3>
              <div className="space-y-2">
                {(progress?.batch_performance || []).map((bp: any) => (
                  <div key={bp.batch_id} className="rounded-xl border border-neutral-200 p-3 text-xs flex items-center justify-between">
                    <div>
                      <div className="font-bold text-neutral-900">{bp.batch_name}</div>
                      <div className="text-neutral-500">{bp.students_count} students • {bp.submissions} submissions</div>
                    </div>
                    <div className="text-right">
                      <div className="font-bold text-orange-600">{bp.accuracy_pct}%</div>
                      <div className="text-[11px] text-rose-600">{bp.needs_help_topics} struggling</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="rounded-2xl border border-neutral-200 bg-white overflow-hidden">
            <div className="px-5 py-3.5 border-b border-neutral-200 font-bold text-sm text-neutral-900">Student Mastery Directory</div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-neutral-50 text-neutral-600">
                  <tr>
                    <th className="text-left px-4 py-2.5">Student</th>
                    <th className="text-left px-4 py-2.5">Batches</th>
                    <th className="text-left px-4 py-2.5">Submissions</th>
                    <th className="text-left px-4 py-2.5">Completed</th>
                    <th className="text-left px-4 py-2.5">Accuracy</th>
                    <th className="text-left px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-100">
                  {(progress?.student_rows || []).map((st: any) => (
                    <tr key={st.student_id} className="hover:bg-orange-50/20">
                      <td className="px-4 py-3 font-semibold text-neutral-900">{st.full_name} <span className="text-neutral-400 font-mono">({st.student_code})</span></td>
                      <td className="px-4 py-3 text-neutral-600">{(st.batches || []).join(', ') || '—'}</td>
                      <td className="px-4 py-3">{st.submissions}</td>
                      <td className="px-4 py-3">{st.completed_questions}</td>
                      <td className="px-4 py-3 font-bold">{st.accuracy_pct}%</td>
                      <td className="px-4 py-3">
                        {st.needs_assistance ? (
                          <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-700 font-bold">Needs Help: {st.struggling_topics.join(', ')}</span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-bold">On Track</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleOpenStudentDetail(st.student_id)}
                          className="rounded-lg border border-neutral-200 px-2.5 py-1 font-semibold hover:bg-neutral-50"
                        >
                          Details
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : (
        <div className="rounded-2xl border border-neutral-200 bg-white p-5 space-y-3">
          <h2 className="text-base font-bold text-neutral-900">Student Data Analytics Feedback</h2>
          {feedbackRows.length === 0 ? (
            <p className="text-xs text-neutral-500">No student feedback submitted yet.</p>
          ) : (
            feedbackRows.map((fb) => (
              <div key={fb.id} className="rounded-xl border border-neutral-200 p-4 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-bold text-neutral-900">
                    {fb.question_title} • <span className="text-orange-700 capitalize">{String(fb.category || '').replace(/_/g, ' ')}</span>
                  </div>
                  <span className="text-neutral-500">{fb.student_name} ({fb.student_code})</span>
                </div>
                {fb.comment && <p className="bg-neutral-50 rounded-lg p-2.5 text-neutral-700">{fb.comment}</p>}
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      apiRequest(`/admin/analytics/feedback/${fb.id}`, {
                        method: 'PUT',
                        body: JSON.stringify({ status: 'resolved', admin_notes: 'Reviewed by instructor' }),
                      }).then(() => loadAll())
                    }
                    className="rounded-lg bg-emerald-600 text-white px-3 py-1 font-semibold"
                  >
                    Mark Resolved
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* Modals */}
      <Modal
        open={Boolean(topicModal)}
        onClose={() => setTopicModal(null)}
        title={topicModal ? `Allowed Functions & Concepts — ${topicModal.name}` : ''}
        footer={
          <>
            <button type="button" onClick={() => setTopicModal(null)} className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" form="topic-registry-form" className="rounded-xl bg-orange-600 text-white px-4 py-2 text-xs font-semibold">Save Registry</button>
          </>
        }
      >
        {topicModal && (
          <form id="topic-registry-form" onSubmit={handleSaveTopicRegistry} className="space-y-4 text-xs">
            <div>
              <label className="block font-bold mb-1">Topic Name</label>
              <input value={topicModal.name} onChange={(e) => setTopicModal({ ...topicModal, name: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>
            <div>
              <label className="block font-bold mb-1">Allowed Functions &amp; Attributes (comma-separated)</label>
              <textarea rows={3} value={topicModal.allowed_functions_text} onChange={(e) => setTopicModal({ ...topicModal, allowed_functions_text: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
            </div>
            <div>
              <label className="block font-bold mb-1">Allowed Concept Tags (comma-separated)</label>
              <textarea rows={2} value={topicModal.allowed_concepts_text} onChange={(e) => setTopicModal({ ...topicModal, allowed_concepts_text: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
            </div>
          </form>
        )}
      </Modal>

      <Modal
        open={Boolean(lessonModal)}
        onClose={() => setLessonModal(null)}
        size="3xl"
        title={lessonModal ? `Edit Lesson — ${lessonModal.title}` : ''}
        footer={
          <>
            <button type="button" onClick={() => setLessonModal(null)} className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" form="lesson-edit-form" className="rounded-xl bg-orange-600 text-white px-4 py-2 text-xs font-semibold">Save Lesson</button>
          </>
        }
      >
        {lessonModal && (
          <form id="lesson-edit-form" onSubmit={handleSaveLesson} className="space-y-3 text-xs">
            <div>
              <label className="block font-bold mb-1">Lesson Title</label>
              <input value={lessonModal.title} onChange={(e) => setLessonModal({ ...lessonModal, title: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>
            <div>
              <label className="block font-bold mb-1">What is this concept?</label>
              <textarea rows={2} value={lessonModal.concept_what} onChange={(e) => setLessonModal({ ...lessonModal, concept_what: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>
            <div>
              <label className="block font-bold mb-1">Simple Analogy</label>
              <textarea rows={2} value={lessonModal.analogy} onChange={(e) => setLessonModal({ ...lessonModal, analogy: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>
            <div>
              <label className="block font-bold mb-1">Example Python Code</label>
              <textarea rows={4} value={lessonModal.example_code} onChange={(e) => setLessonModal({ ...lessonModal, example_code: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
            </div>
            <div>
              <label className="block font-bold mb-1">Reference Notes / Material</label>
              <textarea rows={3} value={lessonModal.reference_material || ''} onChange={(e) => setLessonModal({ ...lessonModal, reference_material: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>
          </form>
        )}
      </Modal>

      <Modal
        open={Boolean(moduleModal)}
        onClose={() => setModuleModal(null)}
        title={moduleModal?.id ? 'Edit Curriculum Module' : 'Create Curriculum Module'}
        footer={
          <>
            <button type="button" onClick={() => setModuleModal(null)} className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" form="module-edit-form" className="rounded-xl bg-orange-600 text-white px-4 py-2 text-xs font-semibold">Save Module</button>
          </>
        }
      >
        {moduleModal && (
          <form id="module-edit-form" onSubmit={handleCreateOrUpdateModule} className="space-y-3 text-xs">
            <div>
              <label className="block font-bold mb-1">Module Title</label>
              <input required value={moduleModal.title} onChange={(e) => setModuleModal({ ...moduleModal, title: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-bold mb-1">Library</label>
                <select value={moduleModal.library} onChange={(e) => setModuleModal({ ...moduleModal, library: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2">
                  {(overview?.metadata?.libraries || []).map((l: any) => (
                    <option key={l.id} value={l.id}>{l.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Stage Number</label>
                <input type="number" min={1} max={10} value={moduleModal.stage_number} onChange={(e) => setModuleModal({ ...moduleModal, stage_number: Number(e.target.value) })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
              </div>
            </div>
            <div>
              <label className="block font-bold mb-1">Description</label>
              <textarea rows={2} value={moduleModal.description} onChange={(e) => setModuleModal({ ...moduleModal, description: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>
          </form>
        )}
      </Modal>

      <Modal
        open={Boolean(questionModal)}
        onClose={() => setQuestionModal(null)}
        size="4xl"
        title={questionModal?.id ? `Edit Exercise — ${questionModal.title}` : 'Create Data Analytics Question'}
        footer={
          <>
            <button type="button" onClick={() => setQuestionModal(null)} className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" form="da-question-form" className="rounded-xl bg-orange-600 text-white px-4 py-2 text-xs font-semibold">Validate &amp; Save Question</button>
          </>
        }
      >
        {questionModal && (
          <form id="da-question-form" onSubmit={handleSaveQuestion} className="space-y-3 text-xs">
            <div className="grid sm:grid-cols-4 gap-3">
              <div>
                <label className="block font-bold mb-1">Library</label>
                <select
                  value={questionModal.library}
                  onChange={(e) => {
                    const nextLib = e.target.value;
                    const matchMod = allModules.find((m: any) => m.library === nextLib) || allModules[0];
                    const matchTopic = matchMod?.topics?.[0];
                    setQuestionModal({
                      ...questionModal,
                      library: nextLib,
                      module_id: matchMod?.id || questionModal.module_id,
                      topic_id: matchTopic?.id || '',
                      topic_name: matchTopic?.name || '',
                    });
                  }}
                  className="w-full rounded-xl border border-neutral-300 px-2.5 py-2"
                >
                  {(overview?.metadata?.libraries || []).map((l: any) => (
                    <option key={l.id} value={l.id}>{l.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Module</label>
                <select
                  value={questionModal.module_id || ''}
                  onChange={(e) => {
                    const mod = allModules.find((m: any) => m.id === e.target.value);
                    const firstTopic = mod?.topics?.[0];
                    setQuestionModal({
                      ...questionModal,
                      module_id: e.target.value,
                      library: mod?.library || questionModal.library,
                      topic_id: firstTopic?.id || '',
                      topic_name: firstTopic?.name || '',
                    });
                  }}
                  className="w-full rounded-xl border border-neutral-300 px-2.5 py-2"
                >
                  {allModules.map((m: any) => (
                    <option key={m.id} value={m.id}>{m.title}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Topic</label>
                <select
                  value={questionModal.topic_id || ''}
                  onChange={(e) => {
                    const mod = allModules.find((m: any) => m.id === questionModal.module_id);
                    const t = (mod?.topics || []).find((x: any) => x.id === e.target.value);
                    setQuestionModal({
                      ...questionModal,
                      topic_id: e.target.value,
                      topic_name: t?.name || questionModal.topic_name,
                    });
                  }}
                  className="w-full rounded-xl border border-neutral-300 px-2.5 py-2"
                >
                  <option value="">-- Select Topic --</option>
                  {(allModules.find((m: any) => m.id === questionModal.module_id)?.topics || []).map((t: any) => (
                    <option key={t.id} value={t.id}>{t.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Question Type</label>
                <select value={questionModal.question_type} onChange={(e) => setQuestionModal({ ...questionModal, question_type: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-2.5 py-2">
                  {QUESTION_TYPE_OPTIONS.map((qt) => (
                    <option key={qt.id} value={qt.id}>{qt.label}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid sm:grid-cols-3 gap-3">
              <div>
                <label className="block font-bold mb-1">Difficulty</label>
                <select value={questionModal.difficulty} onChange={(e) => setQuestionModal({ ...questionModal, difficulty: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-2.5 py-2">
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Evaluation Mode</label>
                <select value={questionModal.eval_mode || 'whitespace'} onChange={(e) => setQuestionModal({ ...questionModal, eval_mode: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-2.5 py-2">
                  <option value="whitespace">Standard Output (Whitespace)</option>
                  <option value="numeric_tolerance">Numeric Tolerance</option>
                  <option value="dataframe">DataFrame Table Match</option>
                  <option value="chart">Matplotlib / Seaborn Chart</option>
                  <option value="exact">Exact Output</option>
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Status</label>
                <select value={questionModal.status} onChange={(e) => setQuestionModal({ ...questionModal, status: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-2.5 py-2">
                  <option value="draft">Draft</option>
                  <option value="published">Published</option>
                </select>
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-bold mb-1">Title</label>
                <input required value={questionModal.title} onChange={(e) => setQuestionModal({ ...questionModal, title: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold mb-1">Dataset Attachment</label>
                <select value={questionModal.dataset_id || ''} onChange={(e) => setQuestionModal({ ...questionModal, dataset_id: e.target.value || null })} className="w-full rounded-xl border border-neutral-300 px-3 py-2">
                  <option value="">None</option>
                  {datasets.map((d) => (
                    <option key={d.id} value={d.id}>{d.name} ({d.filename})</option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block font-bold mb-1">Problem Statement</label>
              <textarea required rows={3} value={questionModal.question_text} onChange={(e) => setQuestionModal({ ...questionModal, question_text: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>

            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-bold mb-1">Starter Code</label>
                <textarea rows={4} value={questionModal.starter_code || ''} onChange={(e) => setQuestionModal({ ...questionModal, starter_code: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
              </div>
              <div>
                <label className="block font-bold mb-1">Verified Reference Solution (Admin Only)</label>
                <textarea rows={4} value={questionModal.reference_solution || ''} onChange={(e) => setQuestionModal({ ...questionModal, reference_solution: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
              </div>
            </div>

            {['mcq', 'output_prediction', 'identify_code'].includes(questionModal.question_type) ? (
              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold mb-1">Options (one per line)</label>
                  <textarea rows={3} value={questionModal.options_text || ''} onChange={(e) => setQuestionModal({ ...questionModal, options_text: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
                </div>
                <div>
                  <label className="block font-bold mb-1">Correct Answer (must match one option)</label>
                  <input value={questionModal.correct_answer || ''} onChange={(e) => setQuestionModal({ ...questionModal, correct_answer: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-neutral-200 p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-neutral-900">Test Cases (Leave Expected Output blank to auto-fill from Reference Solution)</span>
                  <button
                    type="button"
                    onClick={() =>
                      setQuestionModal({
                        ...questionModal,
                        test_cases: [...(questionModal.test_cases || []), { input_data: '', expected_output: '', is_hidden: false }],
                      })
                    }
                    className="rounded-lg bg-neutral-900 text-white px-2.5 py-1 text-[11px] font-semibold"
                  >
                    + Add Test Case
                  </button>
                </div>
                {(questionModal.test_cases || []).map((tc: any, idx: number) => (
                  <div key={idx} className="grid sm:grid-cols-12 gap-2 items-start">
                    <textarea
                      rows={2}
                      placeholder="stdin (optional)"
                      value={tc.input_data || ''}
                      onChange={(e) => {
                        const next = [...(questionModal.test_cases || [])];
                        next[idx] = { ...tc, input_data: e.target.value };
                        setQuestionModal({ ...questionModal, test_cases: next });
                      }}
                      className="sm:col-span-4 rounded-lg border border-neutral-300 p-2 font-mono"
                    />
                    <textarea
                      rows={2}
                      placeholder="expected stdout (auto-filled if blank)"
                      value={tc.expected_output || ''}
                      onChange={(e) => {
                        const next = [...(questionModal.test_cases || [])];
                        next[idx] = { ...tc, expected_output: e.target.value };
                        setQuestionModal({ ...questionModal, test_cases: next });
                      }}
                      className="sm:col-span-5 rounded-lg border border-neutral-300 p-2 font-mono"
                    />
                    <label className="sm:col-span-2 inline-flex items-center gap-1.5 pt-2">
                      <input
                        type="checkbox"
                        checked={Boolean(tc.is_hidden)}
                        onChange={(e) => {
                          const next = [...(questionModal.test_cases || [])];
                          next[idx] = { ...tc, is_hidden: e.target.checked };
                          setQuestionModal({ ...questionModal, test_cases: next });
                        }}
                        className="accent-orange-600"
                      />
                      Hidden
                    </label>
                    <button
                      type="button"
                      onClick={() =>
                        setQuestionModal({
                          ...questionModal,
                          test_cases: (questionModal.test_cases || []).filter((_: any, i: number) => i !== idx),
                        })
                      }
                      className="sm:col-span-1 text-rose-600 font-bold pt-2"
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-bold mb-1">Hints (one per line)</label>
                <textarea rows={2} value={questionModal.hints_text || ''} onChange={(e) => setQuestionModal({ ...questionModal, hints_text: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold mb-1">Explanation</label>
                <textarea rows={2} value={questionModal.explanation || ''} onChange={(e) => setQuestionModal({ ...questionModal, explanation: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
              </div>
            </div>
          </form>
        )}
      </Modal>

      <Modal
        open={Boolean(setModal)}
        onClose={() => setSetModal(null)}
        size="4xl"
        title={setModal?.id ? `Edit Practice Set — ${setModal.title}` : 'Create & Assign Practice Set'}
        footer={
          <>
            <button type="button" onClick={() => setSetModal(null)} className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" form="da-set-form" disabled={savingSet} className="rounded-xl bg-orange-600 text-white px-4 py-2 text-xs font-semibold">
              {savingSet ? 'Saving...' : 'Save Practice Set'}
            </button>
          </>
        }
      >
        {setModal && (
          <form id="da-set-form" onSubmit={handleSavePracticeSet} className="space-y-4 text-xs">
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-bold mb-1">Practice Set Title</label>
                <input required value={setModal.title} onChange={(e) => setSetModal({ ...setModal, title: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold mb-1">Module</label>
                <select
                  value={setModal.module_id || ''}
                  onChange={(e) => {
                    const m = allModules.find((x: any) => x.id === e.target.value);
                    setSetModal({ ...setModal, module_id: e.target.value, library: m?.library || setModal.library });
                  }}
                  className="w-full rounded-xl border border-neutral-300 px-3 py-2"
                >
                  {allModules.map((m: any) => (
                    <option key={m.id} value={m.id}>{m.title}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid sm:grid-cols-3 gap-3">
              <div>
                <label className="block font-bold mb-1">Practice Level</label>
                <select value={setModal.practice_level} onChange={(e) => setSetModal({ ...setModal, practice_level: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2">
                  {LEVEL_OPTIONS.map((lv) => (
                    <option key={lv.id} value={lv.id}>{lv.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Difficulty</label>
                <select value={setModal.difficulty} onChange={(e) => setSetModal({ ...setModal, difficulty: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2">
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                </select>
              </div>
              <div>
                <label className="block font-bold mb-1">Publish Status</label>
                <select value={setModal.status} onChange={(e) => setSetModal({ ...setModal, status: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2">
                  <option value="draft">Save as Draft</option>
                  <option value="published">Publish Immediately</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block font-bold mb-1">Select Questions to Include ({(setModal.question_ids || []).length} selected)</label>
              <div className="max-h-40 overflow-y-auto rounded-xl border border-neutral-200 p-2 space-y-1">
                {questions.map((q) => {
                  const checked = (setModal.question_ids || []).includes(q.id);
                  return (
                    <label key={q.id} className="flex items-center gap-2 p-1.5 rounded-lg hover:bg-neutral-50 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSetModal((s: any) => ({
                            ...s,
                            question_ids: checked ? s.question_ids.filter((id: string) => id !== q.id) : [...(s.question_ids || []), q.id],
                          }))
                        }
                        className="accent-orange-600"
                      />
                      <span className="font-semibold text-neutral-900">{q.title}</span>
                      <span className="text-neutral-500">({q.library} • {q.topic_name})</span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="rounded-xl border border-neutral-200 p-3 space-y-2.5">
              <div className="font-bold text-neutral-900">Assign Batches &amp; Students</div>
              <label className="inline-flex items-center gap-2 font-semibold">
                <input type="checkbox" checked={Boolean(setModal.assign_all)} onChange={(e) => setSetModal({ ...setModal, assign_all: e.target.checked })} className="accent-orange-600" />
                Assign to All Active Students
              </label>
              {!setModal.assign_all && (
                <div className="grid sm:grid-cols-2 gap-3">
                  <div className="max-h-32 overflow-y-auto border border-neutral-200 rounded-lg p-2 space-y-1">
                    <div className="font-bold text-[11px] text-neutral-500 uppercase">Batches</div>
                    {batches.map((b) => {
                      const checked = (setModal.batch_ids || []).includes(b.id);
                      return (
                        <label key={b.id} className="flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setSetModal((s: any) => ({
                                ...s,
                                batch_ids: checked ? s.batch_ids.filter((id: string) => id !== b.id) : [...(s.batch_ids || []), b.id],
                              }))
                            }
                            className="accent-orange-600"
                          />
                          <span>{b.name}</span>
                        </label>
                      );
                    })}
                  </div>
                  <div className="max-h-32 overflow-y-auto border border-neutral-200 rounded-lg p-2 space-y-1">
                    <div className="font-bold text-[11px] text-neutral-500 uppercase">Individual Students</div>
                    {students.filter((st) => st.is_active).map((st) => {
                      const checked = (setModal.student_ids || []).includes(st.id);
                      return (
                        <label key={st.id} className="flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setSetModal((s: any) => ({
                                ...s,
                                student_ids: checked ? s.student_ids.filter((id: string) => id !== st.id) : [...(s.student_ids || []), st.id],
                              }))
                            }
                            className="accent-orange-600"
                          />
                          <span>{st.full_name} ({st.student_code})</span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          </form>
        )}
      </Modal>

      <Modal
        open={Boolean(datasetPreview)}
        onClose={() => setDatasetPreview(null)}
        size="4xl"
        title={datasetPreview ? `${datasetPreview.name} (${datasetPreview.filename})` : ''}
        footer={<button type="button" onClick={() => setDatasetPreview(null)} className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold">Close</button>}
      >
        {datasetPreview && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap gap-2">
              {(datasetPreview.columns_meta || []).map((col: any) => (
                <span key={col.name} className="px-2.5 py-1 rounded-lg bg-neutral-100 border border-neutral-200">
                  <strong>{col.name}</strong> ({col.dtype}, missing: {col.missing})
                </span>
              ))}
            </div>
            <div className="overflow-x-auto border border-neutral-200 rounded-xl">
              <table className="w-full text-xs">
                <thead className="bg-neutral-50">
                  <tr>
                    {(datasetPreview.columns_meta || []).map((col: any) => (
                      <th key={col.name} className="text-left px-3 py-2 font-bold border-b border-neutral-200">{col.name}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-100">
                  {(datasetPreview.sample_rows || []).map((row: string[], rIdx: number) => (
                    <tr key={rIdx}>
                      {row.map((cell, cIdx) => (
                        <td key={cIdx} className="px-3 py-2 font-mono">{cell || 'NULL'}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={uploadDatasetOpen}
        onClose={() => setUploadDatasetOpen(false)}
        title="Upload Synthetic CSV Dataset"
        footer={
          <>
            <button type="button" onClick={() => setUploadDatasetOpen(false)} className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" form="upload-ds-form" className="rounded-xl bg-orange-600 text-white px-4 py-2 text-xs font-semibold">Save Dataset</button>
          </>
        }
      >
        <form id="upload-ds-form" onSubmit={handleUploadDataset} className="space-y-3 text-xs">
          <div>
            <label className="block font-bold mb-1">Dataset Name</label>
            <input required value={dsForm.name} onChange={(e) => setDsForm({ ...dsForm, name: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-bold mb-1">Category</label>
              <input value={dsForm.category} onChange={(e) => setDsForm({ ...dsForm, category: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2" />
            </div>
            <div>
              <label className="block font-bold mb-1">CSV File Upload</label>
              <input type="file" accept=".csv" onChange={(e) => setDsFile(e.target.files?.[0] || null)} className="w-full text-xs" />
            </div>
          </div>
          {!dsFile && (
            <>
              <div>
                <label className="block font-bold mb-1">Filename (e.g. retail_sales.csv)</label>
                <input required={!dsFile} value={dsForm.filename} onChange={(e) => setDsForm({ ...dsForm, filename: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
              </div>
              <div>
                <label className="block font-bold mb-1">Or Paste CSV Content</label>
                <textarea required={!dsFile} rows={4} value={dsForm.csv_content} onChange={(e) => setDsForm({ ...dsForm, csv_content: e.target.value })} className="w-full rounded-xl border border-neutral-300 px-3 py-2 font-mono" />
              </div>
            </>
          )}
        </form>
      </Modal>

      <Modal
        open={Boolean(studentDetail)}
        onClose={() => setStudentDetail(null)}
        size="3xl"
        title={studentDetail ? `Student Mastery Detail — ${studentDetail.student?.full_name}` : ''}
        footer={<button type="button" onClick={() => setStudentDetail(null)} className="rounded-xl border border-neutral-200 px-4 py-2 text-xs font-semibold">Close</button>}
      >
        {studentDetail && (
          <div className="space-y-4 text-xs">
            <div className="space-y-2">
              <h4 className="font-bold text-neutral-900">Topic Mastery Breakdown</h4>
              {(studentDetail.topic_details || []).map((td: any) => (
                <div key={td.topic_id} className="rounded-xl border border-neutral-200 p-3 flex justify-between items-center">
                  <div>
                    <div className="font-bold">{td.topic_name}</div>
                    <div className="text-neutral-500">Attempted: {td.questions_attempted} • Correct: {td.correct_answers} • Hints used: {td.hints_used}</div>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full bg-orange-100 text-orange-800 font-bold uppercase">{td.mastery_status} ({td.accuracy_pct}%)</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteQTarget)}
        title="Delete Analytics Question"
        message={`Delete "${deleteQTarget?.title}"?`}
        confirmLabel="Delete"
        danger
        onConfirm={handleDeleteQuestion}
        onCancel={() => setDeleteQTarget(null)}
      />

      <BatchAnalyticsAccessModal
        batchId={accessModalBatch?.id || null}
        batchName={accessModalBatch?.name}
        onClose={() => setAccessModalBatch(null)}
        onSaved={loadAll}
      />
    </div>
  );
};
