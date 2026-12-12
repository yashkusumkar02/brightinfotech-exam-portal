import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  Archive,
  BarChart3,
  CheckCircle2,
  ClipboardList,
  Clock,
  Copy,
  Cpu,
  Download,
  Edit3,
  Eye,
  FileBarChart2,
  FileSpreadsheet,
  FileText,
  FileUp,
  KeyRound,
  Layers,
  Play,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Users,
  X,
  XCircle,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadFileWithAuth } from '../services/api';
import { Batch, Exam, Student } from '../types';

function sanitizeExamFilename(title: string): string {
  const cleaned = (title || 'Exam').trim().replace(/[^A-Za-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
  return (cleaned || 'Exam').slice(0, 60);
}

function parseTimeMinutes(hhmm: string): number {
  const [h, m] = (hhmm || '00:00').split(':').map((n) => Number(n));
  if (Number.isNaN(h) || Number.isNaN(m)) return 0;
  return h * 60 + m;
}

function formatMinutesHHMM(totalMinutes: number): string {
  const clamped = Math.max(0, Math.min(23 * 60 + 59, totalMinutes));
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

type ExamWorkspaceTab = 'config' | 'students' | 'bank' | 'papers' | 'progress' | 'codes' | 'reports';

function distributeDifficultyCounts(
  total: number,
  easyPct: number,
  mediumPct: number,
  hardPct: number,
): { easy: number; medium: number; hard: number } {
  const n = Math.max(0, Math.round(total));
  if (n === 0) return { easy: 0, medium: 0, hard: 0 };
  const pctSum = Math.max(1, easyPct + mediumPct + hardPct);
  const raw = [
    { key: 'easy' as const, val: (n * Math.max(0, easyPct)) / pctSum },
    { key: 'medium' as const, val: (n * Math.max(0, mediumPct)) / pctSum },
    { key: 'hard' as const, val: (n * Math.max(0, hardPct)) / pctSum },
  ];
  const counts = {
    easy: Math.floor(raw[0].val),
    medium: Math.floor(raw[1].val),
    hard: Math.floor(raw[2].val),
  };
  let rem = n - (counts.easy + counts.medium + counts.hard);
  raw.sort((a, b) => (b.val - Math.floor(b.val)) - (a.val - Math.floor(a.val)));
  for (let i = 0; i < raw.length && rem > 0; i++) {
    counts[raw[i].key] += 1;
    rem -= 1;
  }
  return counts;
}

const DEFAULT_FORM = {
  title: '',
  description: '',
  course_name: 'Python Programming',
  batch_id: '',
  batch_ids: [] as string[],
  student_ids: [] as string[],
  syllabus_topics_text: 'Variables, Data Types, Operators, Conditional Statements, For Loops, Functions',
  syllabus_text: '',
  reference_study_material: '',
  exam_date: new Date().toISOString().slice(0, 10),
  start_time: '09:00',
  end_time: '23:00',
  duration_minutes: 60,
  total_marks: 50,
  passing_percentage: 40,
  mcq_count: 7,
  output_count: 5,
  coding_count: 3,
  easy_pct: 70,
  medium_pct: 30,
  hard_pct: 0,
  easy_count: 11,
  medium_count: 4,
  hard_count: 0,
  difficulty: 'mixed',
  negative_marking_enabled: false,
  negative_marks_per_wrong: 0.25,
  randomize_questions: true,
  randomize_options: true,
  allow_navigation: true,
  require_camera_proctoring: true,
  require_fullscreen: true,
  monitor_tab_switch: true,
  detect_multiple_faces: true,
  detect_no_face: true,
  require_microphone: false,
  capture_evidence: false,
  evidence_retention_days: 30,
  allow_question_pool_reuse: false,
  selected_ai_provider: '',
  selected_ai_model: '',
  paper_reserve_ratio: 1.5,
  max_tokens_budget: '',
  max_tokens_per_student: 8000,
  max_attempts: 1,
  warning_threshold: 5,
  max_tab_switches: 2,
  results_released: false,
  instructions:
    '1. Webcam preview must stay active during the examination (microphone is only requested if enabled).\n2. Fullscreen mode is required; do not switch tabs, exit fullscreen, copy/paste, or open a second session.',
};

export const AdminExamsPage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [exams, setExams] = useState<Exam[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [students, setStudents] = useState<Student[]>([]);
  const [aiProviders, setAiProviders] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState<Exam | null>(null);
  const [form, setForm] = useState({ ...DEFAULT_FORM });
  const [studentSearch, setStudentSearch] = useState('');
  const [initialAssignedIds, setInitialAssignedIds] = useState<string[]>([]);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [submittingExam, setSubmittingExam] = useState(false);
  const [pendingArchive, setPendingArchive] = useState<Exam | null>(null);
  const [confirmFreshRegen, setConfirmFreshRegen] = useState(false);

  // 7-Section Exam Workspace State
  const [viewExam, setViewExam] = useState<Exam | null>(null);
  const [activeTab, setActiveTab] = useState<ExamWorkspaceTab>('config');
  const [codesData, setCodesData] = useState<any>(null);
  const [loadingCodes, setLoadingCodes] = useState(false);
  const [showStudentCodes, setShowStudentCodes] = useState(false);
  const [pendingRegenerate, setPendingRegenerate] = useState<{
    exam: Exam;
    studentId: string;
    studentName: string;
  } | null>(null);
  const [assignmentsData, setAssignmentsData] = useState<any>(null);
  const [statsData, setStatsData] = useState<any>(null);
  const [monitoringData, setMonitoringData] = useState<any>(null);

  // New Pre-Generation & Bank/Paper Inspector States
  const [genStatus, setGenStatus] = useState<any>(null);
  const [genLogs, setGenLogs] = useState<any[]>([]);
  const [questionBank, setQuestionBank] = useState<any[]>([]);
  const [studentPapers, setStudentPapers] = useState<any[]>([]);
  const [previewPaper, setPreviewPaper] = useState<any>(null);
  const [triggeringGen, setTriggeringGen] = useState(false);
  const [regeneratingQId, setRegeneratingQId] = useState<string | null>(null);
  const [regeneratingStudentId, setRegeneratingStudentId] = useState<string | null>(null);
  const [genProviderOverride, setGenProviderOverride] = useState('');
  const [genReserveOverride, setGenReserveOverride] = useState(1.5);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [eList, bList, sList, pList] = await Promise.all([
        apiRequest<Exam[]>('/admin/exams'),
        apiRequest<Batch[]>('/admin/batches'),
        apiRequest<Student[]>('/admin/students'),
        apiRequest<any[]>('/admin/ai-providers').catch(() => []),
      ]);
      setExams(eList);
      setBatches(bList);
      setStudents(sList);
      setAiProviders(Array.isArray(pList) ? pList : []);
    } catch (err: any) {
      showToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const totalQuestionCount =
    Number(form.mcq_count || 0) +
    Number(form.output_count || 0) +
    Number(form.coding_count || 0);

  const difficultySum =
    Number(form.easy_count || 0) +
    Number(form.medium_count || 0) +
    Number(form.hard_count || 0);

  const scheduleValidation = useMemo(() => {
    const startMin = parseTimeMinutes(form.start_time);
    const endMin = parseTimeMinutes(form.end_time);
    const dur = Number(form.duration_minutes || 0);
    if (endMin <= startMin) {
      return { valid: false, message: 'End Time must be strictly after Start Time.', latestStart: '--:--' };
    }
    const windowMin = endMin - startMin;
    if (dur <= 0 || dur > windowMin) {
      return {
        valid: false,
        message: `Duration (${dur} mins) exceeds availability window (${windowMin} mins). Reduce duration or extend End Time.`,
        latestStart: '--:--',
      };
    }
    return {
      valid: true,
      message: '',
      latestStart: formatMinutesHHMM(endMin - dur),
    };
  }, [form.start_time, form.end_time, form.duration_minutes]);

  const openCreate = () => {
    setEditing(null);
    setInitialAssignedIds([]);
    setStudentSearch('');
    setForm({
      ...DEFAULT_FORM,
      exam_date: new Date().toISOString().slice(0, 10),
      batch_ids: [],
      student_ids: [],
    });
    setShowModal(true);
  };

  const openEdit = (ex: Exam) => {
    setEditing(ex);
    const assignedIds = ex.assigned_student_ids || [];
    const exBatchIds = ex.batch_ids && ex.batch_ids.length > 0 ? ex.batch_ids : ex.batch_id ? [ex.batch_id] : [];
    setInitialAssignedIds(assignedIds);
    setStudentSearch('');
    setForm({
      ...DEFAULT_FORM,
      title: ex.title,
      description: ex.description || '',
      course_name: ex.course_name,
      batch_id: ex.batch_id || '',
      batch_ids: exBatchIds,
      student_ids: assignedIds,
      syllabus_topics_text: (ex.syllabus_topics || []).join(', '),
      syllabus_text: '',
      reference_study_material: ex.reference_study_material || '',
      exam_date: ex.exam_date,
      start_time: ex.start_time.slice(0, 5),
      end_time: ex.end_time.slice(0, 5),
      duration_minutes: ex.duration_minutes,
      total_marks: ex.total_marks,
      passing_percentage: ex.passing_percentage ?? 40,
      mcq_count: ex.mcq_count,
      output_count: ex.output_count,
      coding_count: ex.coding_count,
      easy_pct: Math.round(((ex.easy_count || 0) / Math.max(1, (ex.easy_count || 0) + (ex.medium_count || 0) + (ex.hard_count || 0))) * 100) || 20,
      medium_pct: Math.round(((ex.medium_count || 0) / Math.max(1, (ex.easy_count || 0) + (ex.medium_count || 0) + (ex.hard_count || 0))) * 100) || 50,
      hard_pct: Math.round(((ex.hard_count || 0) / Math.max(1, (ex.easy_count || 0) + (ex.medium_count || 0) + (ex.hard_count || 0))) * 100) || 30,
      easy_count: ex.easy_count,
      medium_count: ex.medium_count,
      hard_count: ex.hard_count,
      difficulty: ex.difficulty,
      negative_marking_enabled: ex.negative_marking_enabled,
      negative_marks_per_wrong: ex.negative_marks_per_wrong,
      randomize_questions: ex.randomize_questions,
      randomize_options: ex.randomize_options,
      allow_navigation: ex.allow_navigation,
      require_camera_proctoring: ex.require_camera_proctoring ?? true,
      require_fullscreen: ex.require_fullscreen ?? true,
      monitor_tab_switch: ex.monitor_tab_switch ?? true,
      detect_multiple_faces: ex.detect_multiple_faces ?? true,
      detect_no_face: ex.detect_no_face ?? true,
      require_microphone: ex.require_microphone ?? false,
      capture_evidence: ex.capture_evidence ?? false,
      evidence_retention_days: ex.evidence_retention_days ?? 30,
      allow_question_pool_reuse: ex.allow_question_pool_reuse ?? false,
      selected_ai_provider: ex.selected_ai_provider || '',
      selected_ai_model: ex.selected_ai_model || '',
      paper_reserve_ratio: ex.paper_reserve_ratio ?? 1.5,
      max_tokens_budget: ex.max_tokens_budget != null ? String(ex.max_tokens_budget) : '',
      max_tokens_per_student: ex.max_tokens_per_student ?? 8000,
      max_attempts: ex.max_attempts,
      warning_threshold: ex.warning_threshold ?? 5,
      max_tab_switches: ex.max_tab_switches ?? 2,
      results_released: ex.results_released,
      instructions: ex.instructions || '',
    });
    setShowModal(true);
  };

  const getActiveBatchStudentIds = (batchId: string) =>
    students.filter((s) => s.is_active && s.batches.some((b) => b.id === batchId)).map((s) => s.id);

  const toggleBatchSelection = (batchId: string, checked: boolean) => {
    setForm((prev) => {
      const nextBatchIds = checked
        ? Array.from(new Set([...prev.batch_ids, batchId]))
        : prev.batch_ids.filter((id) => id !== batchId);
      const batchStuIds = getActiveBatchStudentIds(batchId);
      let nextStudentIds = prev.student_ids;
      if (checked) {
        nextStudentIds = Array.from(new Set([...prev.student_ids, ...batchStuIds]));
      } else {
        const remainingBatchMemberIds = new Set(
          nextBatchIds.flatMap((bid) => getActiveBatchStudentIds(bid)),
        );
        nextStudentIds = prev.student_ids.filter(
          (sid) => !batchStuIds.includes(sid) || remainingBatchMemberIds.has(sid),
        );
      }
      return { ...prev, batch_ids: nextBatchIds, student_ids: nextStudentIds };
    });
  };

  const selectAllInSelectedBatches = () => {
    setForm((prev) => {
      const allInSelected = prev.batch_ids.flatMap((bid) => getActiveBatchStudentIds(bid));
      return {
        ...prev,
        student_ids: Array.from(new Set([...prev.student_ids, ...allInSelected])),
      };
    });
  };

  const studentsInSelectedBatchesCount = new Set(
    form.batch_ids.flatMap((bid) => getActiveBatchStudentIds(bid)),
  ).size;
  const alreadyAssignedCount = initialAssignedIds.filter((id) => form.student_ids.includes(id)).length;
  const newlySelectedCount = form.student_ids.filter((id) => !initialAssignedIds.includes(id)).length;
  const totalEligibleCount = form.student_ids.length;

  const handleSyllabusDocUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingDoc(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await apiRequest<{ filename: string; extracted_length: number; syllabus_text: string }>(
        '/admin/questions/parse-syllabus',
        { method: 'POST', body: fd },
      );
      setForm((prev) => ({
        ...prev,
        syllabus_text: prev.syllabus_text
          ? `${prev.syllabus_text}\n\n${res.syllabus_text}`
          : res.syllabus_text,
      }));
      showToast(`Extracted ${res.extracted_length} characters from ${res.filename}.`, 'success');
    } catch (err: any) {
      showToast(err.message || 'Failed to parse syllabus document.', 'error');
    } finally {
      setUploadingDoc(false);
      e.target.value = '';
    }
  };

  const saveExam = async (e: React.FormEvent, openPrepareAfter = false) => {
    e.preventDefault();
    if (!scheduleValidation.valid) {
      showToast(scheduleValidation.message, 'error');
      return;
    }
    if (totalQuestionCount <= 0) {
      showToast('Configure at least 1 question across MCQ, Output Prediction, or Coding.', 'error');
      return;
    }
    if (difficultySum > 0 && difficultySum !== totalQuestionCount) {
      showToast(
        `Difficulty breakdown (Easy+Medium+Hard = ${difficultySum}) must equal Total Questions (${totalQuestionCount}).`,
        'error',
      );
      return;
    }

    setSubmittingExam(true);
    try {
      const targetStudentIds = Array.from(new Set(form.student_ids));
      const fullSelectedBatchIds = form.batch_ids.filter((bid) => {
        const members = getActiveBatchStudentIds(bid);
        return members.length > 0 && members.every((sid) => targetStudentIds.includes(sid));
      });

      let savedExam: Exam;
      if (editing && (editing.status === 'live' || editing.status === 'active' || editing.status === 'completed')) {
        savedExam = await apiRequest<Exam>(`/admin/exams/${editing.id}`, {
          method: 'PUT',
          body: JSON.stringify({
            exam_date: form.exam_date,
            start_time: `${form.start_time}:00`,
            end_time: `${form.end_time}:00`,
            results_released: form.results_released,
            batch_ids: fullSelectedBatchIds,
            student_ids: targetStudentIds,
          }),
        });
        showToast('Examination schedule updated.', 'success');
      } else {
        const payload = {
          title: form.title,
          description: form.description || null,
          course_name: form.course_name,
          batch_id: fullSelectedBatchIds.length === 1 ? fullSelectedBatchIds[0] : null,
          batch_ids: fullSelectedBatchIds,
          student_ids: targetStudentIds,
          syllabus_topics: form.syllabus_topics_text
            .split(',')
            .map((t) => t.trim())
            .filter(Boolean),
          syllabus_text: form.syllabus_text.trim() || null,
          reference_study_material: form.reference_study_material.trim() || null,
          exam_date: form.exam_date,
          start_time: `${form.start_time}:00`,
          end_time: `${form.end_time}:00`,
          duration_minutes: Number(form.duration_minutes),
          total_marks: Number(form.total_marks),
          passing_percentage: Number(form.passing_percentage),
          mcq_count: Number(form.mcq_count),
          output_count: Number(form.output_count),
          coding_count: Number(form.coding_count),
          easy_count: Number(form.easy_count),
          medium_count: Number(form.medium_count),
          hard_count: Number(form.hard_count),
          difficulty:
            Number(form.hard_count) === 0 && Number(form.medium_count) === 0
              ? 'easy'
              : Number(form.easy_count) === 0 && Number(form.hard_count) === 0
              ? 'medium'
              : Number(form.easy_count) === 0 && Number(form.medium_count) === 0
              ? 'hard'
              : 'mixed',
          negative_marking_enabled: form.negative_marking_enabled,
          negative_marks_per_wrong: Number(form.negative_marks_per_wrong),
          randomize_questions: form.randomize_questions,
          randomize_options: form.randomize_options,
          allow_navigation: form.allow_navigation,
          require_camera_proctoring: form.require_camera_proctoring,
          require_fullscreen: form.require_fullscreen,
          monitor_tab_switch: form.monitor_tab_switch,
          detect_multiple_faces: form.detect_multiple_faces,
          detect_no_face: form.detect_no_face,
          require_microphone: form.require_microphone,
          capture_evidence: form.capture_evidence,
          evidence_retention_days: Number(form.evidence_retention_days || 30),
          allow_question_pool_reuse: form.allow_question_pool_reuse,
          selected_ai_provider: form.selected_ai_provider || null,
          selected_ai_model: form.selected_ai_model || null,
          paper_reserve_ratio: Number(form.paper_reserve_ratio || 1.5),
          max_tokens_budget: form.max_tokens_budget ? Number(form.max_tokens_budget) : null,
          max_tokens_per_student: form.max_tokens_per_student ? Number(form.max_tokens_per_student) : 8000,
          max_attempts: Number(form.max_attempts),
          warning_threshold: Number(form.warning_threshold),
          max_tab_switches: Number(form.max_tab_switches || 2),
          results_released: form.results_released,
          instructions: form.instructions,
        };

        if (editing) {
          savedExam = await apiRequest<Exam>(`/admin/exams/${editing.id}`, {
            method: 'PUT',
            body: JSON.stringify(payload),
          });
          showToast('Examination draft updated.', 'success');
        } else {
          savedExam = await apiRequest<Exam>('/admin/exams', {
            method: 'POST',
            body: JSON.stringify(payload),
          });
          showToast('Exam created as Draft. Generate question papers before publishing.', 'success');
        }
      }

      setShowModal(false);
      await loadAll();
      if (openPrepareAfter) {
        await openExamDetails(savedExam, false, 'progress');
      }
    } catch (err: any) {
      showToast(err.message, 'error');
    } finally {
      setSubmittingExam(false);
    }
  };

  const transitionStatus = async (exam: Exam, newStatus: string) => {
    try {
      await apiRequest(`/admin/exams/${exam.id}/status?new_status=${newStatus}`, {
        method: 'POST',
      });
      showToast(`Examination marked ${newStatus}.`, 'success');
      await loadAll();
      if (viewExam?.id === exam.id) {
        const refreshed = await apiRequest<Exam>(`/admin/exams/${exam.id}`).catch(() => null);
        if (refreshed) setViewExam(refreshed);
      }
    } catch (err: any) {
      showToast(err.message, 'error');
      if (String(err.message || '').toLowerCase().includes('pre-generate')) {
        await openExamDetails(exam, false, 'progress');
      }
    }
  };

  const confirmArchiveExam = async () => {
    if (!pendingArchive) return;
    const target = pendingArchive;
    setPendingArchive(null);
    try {
      await apiRequest(`/admin/exams/${target.id}/archive`, { method: 'POST' });
      showToast(`"${target.title}" moved to Archived Exams.`, 'success');
      loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to archive examination', 'error');
    }
  };

  const fetchExamCodes = async (exam: Exam) => {
    setLoadingCodes(true);
    try {
      const data = await apiRequest<any>(`/admin/exams/${exam.id}/codes`);
      setCodesData(data);
    } catch (err: any) {
      showToast(err.message, 'error');
    } finally {
      setLoadingCodes(false);
    }
  };

  const fetchWorkspaceSection = useCallback(
    async (exam: Exam, tab: ExamWorkspaceTab) => {
      try {
        if (tab === 'students') {
          const data = await apiRequest<any>(`/admin/exams/${exam.id}/assignments`);
          setAssignmentsData({ exam, ...data });
        } else if (tab === 'bank') {
          const rows = await apiRequest<any[]>(`/admin/exams/${exam.id}/question-bank`);
          setQuestionBank(Array.isArray(rows) ? rows : []);
        } else if (tab === 'papers') {
          const rows = await apiRequest<any[]>(`/admin/exams/${exam.id}/papers`);
          setStudentPapers(Array.isArray(rows) ? rows : []);
        } else if (tab === 'progress') {
          const [st, logs] = await Promise.all([
            apiRequest<any>(`/admin/exams/${exam.id}/generation-status`),
            apiRequest<any[]>(`/admin/exams/${exam.id}/generation-logs`).catch(() => []),
          ]);
          setGenStatus(st);
          setGenLogs(Array.isArray(logs) ? logs : []);
        } else if (tab === 'codes') {
          await fetchExamCodes(exam);
        } else if (tab === 'reports') {
          const st = await apiRequest<any>(`/admin/exams/${exam.id}/statistics`);
          setStatsData(st);
        }
      } catch (err: any) {
        showToast(err.message || 'Failed to load workspace section', 'error');
      }
    },
    [showToast],
  );

  const openExamDetails = async (
    exam: Exam,
    revealCodes = false,
    initialTab: ExamWorkspaceTab = 'config',
  ) => {
    setViewExam(exam);
    setActiveTab(initialTab);
    setShowStudentCodes(revealCodes);
    setPreviewPaper(null);
    setGenProviderOverride(exam.selected_ai_provider || '');
    setGenReserveOverride(exam.paper_reserve_ratio ?? 1.5);
    setCodesData(null);
    setGenStatus(null);
    setQuestionBank([]);
    setStudentPapers([]);
    setAssignmentsData(null);
    setStatsData(null);
    await Promise.all([
      fetchExamCodes(exam),
      apiRequest<any>(`/admin/exams/${exam.id}/generation-status`)
        .then((st) => setGenStatus(st))
        .catch(() => null),
      initialTab !== 'config' && initialTab !== 'codes' && initialTab !== 'progress'
        ? fetchWorkspaceSection(exam, initialTab)
        : Promise.resolve(),
      initialTab === 'progress'
        ? fetchWorkspaceSection(exam, 'progress')
        : Promise.resolve(),
    ]);
  };

  // Auto-poll real generation status while job is running
  useEffect(() => {
    if (!viewExam || activeTab !== 'progress' || genStatus?.status !== 'running') return;
    const timer = window.setInterval(async () => {
      try {
        const [st, logs] = await Promise.all([
          apiRequest<any>(`/admin/exams/${viewExam.id}/generation-status`),
          apiRequest<any[]>(`/admin/exams/${viewExam.id}/generation-logs`).catch(() => []),
        ]);
        setGenStatus(st);
        setGenLogs(Array.isArray(logs) ? logs : []);
        if (st.status !== 'running') {
          loadAll();
        }
      } catch {
        // Ignore transient poll hiccup
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [viewExam, activeTab, genStatus?.status, loadAll]);

  const handleGenerationAction = async (
    action: 'full' | 'bank' | 'missing' | 'retry_failed' | 'assemble' | 'fresh',
  ) => {
    if (!viewExam) return;
    setTriggeringGen(true);
    try {
      const endpointMap: Record<string, string> = {
        full: `/admin/exams/${viewExam.id}/generate-papers`,
        fresh: `/admin/exams/${viewExam.id}/generate-papers`,
        bank: `/admin/exams/${viewExam.id}/generate-bank`,
        missing: `/admin/exams/${viewExam.id}/generate-missing`,
        retry_failed: `/admin/exams/${viewExam.id}/retry-failed-categories`,
        assemble: `/admin/exams/${viewExam.id}/assemble-papers`,
      };
      const isSyncAssemble = action === 'assemble';
      const res = await apiRequest<any>(endpointMap[action], {
        method: 'POST',
        body: JSON.stringify({
          provider: genProviderOverride || null,
          reserve_ratio: Number(genReserveOverride || 1.5),
          resume: action !== 'fresh',
          background: !isSyncAssemble,
        }),
      });
      setGenStatus((prev: any) => ({ ...(prev || {}), ...res }));
      const toastMsg =
        action === 'assemble'
          ? 'Student papers assembled cleanly from validated Question Bank (0 AI calls).'
          : action === 'missing' || action === 'retry_failed'
          ? 'Generating only missing question categories while preserving existing validated questions...'
          : action === 'bank'
          ? 'Generating Question Bank...'
          : 'Pre-generation started. Monitoring live backend progress...';
      showToast(toastMsg, action === 'assemble' ? 'success' : 'info');
      await fetchWorkspaceSection(viewExam, 'progress');
      if (action === 'assemble') loadAll();
    } catch (err: any) {
      showToast(err.message || 'Failed to start generation action', 'error');
    } finally {
      setTriggeringGen(false);
    }
  };

  const handleResetStuckJob = async () => {
    if (!viewExam) return;
    setTriggeringGen(true);
    try {
      await apiRequest(`/admin/exams/${viewExam.id}/reset-generation-job`, { method: 'POST' });
      showToast('Generation job unlocked. You can now retry or start a new batch.', 'info');
      await fetchWorkspaceSection(viewExam, 'progress');
    } catch (err: any) {
      showToast(err.message || 'Failed to reset generation job', 'error');
    } finally {
      setTriggeringGen(false);
    }
  };

  const handleRegenerateBankQuestion = async (questionId: string) => {
    if (!viewExam) return;
    setRegeneratingQId(questionId);
    try {
      await apiRequest(`/admin/exams/${viewExam.id}/questions/${questionId}/regenerate`, {
        method: 'POST',
      });
      showToast('Question regenerated and validated in Question Bank.', 'success');
      await fetchWorkspaceSection(viewExam, 'bank');
    } catch (err: any) {
      showToast(err.message || 'Failed to regenerate question', 'error');
    } finally {
      setRegeneratingQId(null);
    }
  };

  const handlePreviewStudentPaper = async (paperId: string) => {
    if (!viewExam) return;
    try {
      const data = await apiRequest<any>(`/admin/exams/${viewExam.id}/papers/${paperId}`);
      setPreviewPaper(data);
    } catch (err: any) {
      showToast(err.message || 'Failed to load student paper preview', 'error');
    }
  };

  const handleRegenerateStudentPaper = async (studentId: string) => {
    if (!viewExam) return;
    setRegeneratingStudentId(studentId);
    try {
      await apiRequest(`/admin/exams/${viewExam.id}/students/${studentId}/regenerate-paper`, {
        method: 'POST',
        body: JSON.stringify({ provider: genProviderOverride || null }),
      });
      showToast('New distinct Student Exam Paper generated from shared bank.', 'success');
      await fetchWorkspaceSection(viewExam, 'papers');
    } catch (err: any) {
      showToast(err.message || 'Failed to regenerate student paper', 'error');
    } finally {
      setRegeneratingStudentId(null);
    }
  };

  const revokeStudentCode = async (exam: Exam, studentId: string) => {
    try {
      await apiRequest(`/admin/exams/${exam.id}/students/${studentId}/revoke-access`, { method: 'POST' });
      showToast('Student access code revoked.', 'success');
      if (assignmentsData?.exam?.id === exam.id) await fetchWorkspaceSection(exam, 'students');
      if (viewExam?.id === exam.id) await fetchExamCodes(exam);
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const handleGenerateCodes = async (exam: Exam) => {
    setLoadingCodes(true);
    try {
      const res = await apiRequest<any>(`/admin/exams/${exam.id}/codes/generate`, { method: 'POST' });
      if (res.summary) setCodesData(res.summary);
      else await fetchExamCodes(exam);
      showToast(
        `Access codes ready: ${res.newly_generated || 0} generated, ${res.reused_existing || 0} existing reused.`,
        'success',
      );
      loadAll();
    } catch (err: any) {
      showToast(err.message, 'error');
    } finally {
      setLoadingCodes(false);
    }
  };

  const handleDownloadCodesExcel = async (exam: Exam) => {
    try {
      const filename = `BrightInfoTech_${sanitizeExamFilename(exam.title)}_Student_Codes.xlsx`;
      await downloadFileWithAuth(`/admin/exams/${exam.id}/codes/excel`, filename);
      showToast(`Downloaded ${filename}`, 'success');
    } catch (err: any) {
      showToast(err.message || 'Failed to download Excel file', 'error');
    }
  };

  const handleDownloadInstructionsPdf = async (exam: Exam) => {
    try {
      const filename = `BrightInfoTech_${sanitizeExamFilename(exam.title)}_Student_Instructions.pdf`;
      await downloadFileWithAuth(`/admin/exams/${exam.id}/instructions-pdf`, filename);
      showToast(`Downloaded ${filename}`, 'success');
    } catch (err: any) {
      showToast(err.message || 'Failed to download Instructions PDF', 'error');
    }
  };

  const requestRegenerateStudentCode = (exam: Exam, studentId: string, studentName: string) => {
    setPendingRegenerate({ exam, studentId, studentName });
  };

  const confirmRegenerateStudentCode = async () => {
    if (!pendingRegenerate) return;
    const { exam, studentId } = pendingRegenerate;
    setPendingRegenerate(null);
    try {
      const res = await apiRequest<any>(`/admin/exams/${exam.id}/students/${studentId}/regenerate-code`, {
        method: 'POST',
        body: JSON.stringify({ send_email: false }),
      });
      const first = res.dispatches?.[0];
      showToast(`New code generated: ${first?.access_code || 'OK'} (old code revoked)`, 'success');
      if (assignmentsData?.exam?.id === exam.id) await fetchWorkspaceSection(exam, 'students');
      if (viewExam?.id === exam.id) await fetchExamCodes(exam);
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const downloadAuditExport = async (exam: Exam) => {
    try {
      const report = await apiRequest<any>(`/admin/exams/${exam.id}/audit-export`);
      const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `audit_report_${exam.id.slice(0, 8)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      showToast('Exam audit report exported.', 'success');
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const openMonitoring = async (exam: Exam) => {
    try {
      const res = await apiRequest<any>(`/admin/exams/${exam.id}/monitoring`);
      setMonitoringData({ exam, ...res });
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  if (loading) return <LoadingSpinner label="Loading Smart Examinations..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <ClipboardList className="w-6 h-6 text-indigo-600" /> Smart Pre-Generated Examinations
          </h1>
          <p className="text-sm text-slate-500">
            Configure IST schedules, generate validated Question Banks and unique per-student papers in advance, then publish for Excel code distribution.
          </p>
        </div>
        <button
          onClick={openCreate}
          className="inline-flex items-center gap-1.5 rounded-xl bg-navy-800 hover:bg-navy-700 text-white px-4 py-2 text-sm font-semibold"
        >
          <Plus className="w-4 h-4" /> Create Smart Exam
        </button>
      </div>

      {/* Modern Exam Management Table */}
      <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3 text-left">Exam Name</th>
              <th className="px-4 py-3 text-left">Students / Papers</th>
              <th className="px-4 py-3 text-left">Marks / Questions</th>
              <th className="px-4 py-3 text-left">IST Schedule & Duration</th>
              <th className="px-4 py-3 text-left">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {exams.map((ex) => {
              const totalQs = ex.mcq_count + ex.output_count + ex.coding_count;
              const latestStart =
                ex.latest_start_time?.slice(0, 5) ||
                formatMinutesHHMM(parseTimeMinutes(ex.end_time.slice(0, 5)) - ex.duration_minutes);
              return (
                <tr key={ex.id} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/30">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900 dark:text-white">{ex.title}</div>
                    <div className="text-xs text-slate-500">{ex.course_name} • {ex.batch_name || 'Custom Selection'}</div>
                  </td>
                  <td className="px-4 py-3 text-xs space-y-1">
                    <div><span className="font-semibold">{ex.assigned_student_count}</span> assigned</div>
                    <div>
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                          ex.papers_ready
                            ? 'bg-emerald-100 text-emerald-700'
                            : 'bg-amber-100 text-amber-700'
                        }`}
                      >
                        {ex.papers_ready ? 'Papers Ready' : 'Papers Pending'}
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs">
                    <span className="font-semibold">{ex.total_marks}</span> marks
                    <div className="text-[11px] text-slate-400">
                      {totalQs} Qs (MCQ {ex.mcq_count} • Out {ex.output_count} • Code {ex.coding_count})
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs">
                    <div>{ex.exam_date} ({ex.start_time.slice(0, 5)}–{ex.end_time.slice(0, 5)} IST)</div>
                    <div className="text-[11px] text-slate-400">
                      {ex.duration_minutes} mins • Latest Start: {latestStart}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-xs font-semibold capitalize ${
                        ex.status === 'live'
                          ? 'bg-emerald-100 text-emerald-700'
                          : ex.status === 'scheduled'
                          ? 'bg-indigo-100 text-indigo-700'
                          : ex.status === 'completed'
                          ? 'bg-slate-200 text-slate-700'
                          : ex.status === 'cancelled'
                          ? 'bg-rose-100 text-rose-700'
                          : 'bg-amber-100 text-amber-700'
                      }`}
                    >
                      {ex.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex flex-wrap justify-end gap-1.5">
                      <button
                        onClick={() => openExamDetails(ex, false, 'config')}
                        className="rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
                        title="Open 7-Section Exam Workspace"
                      >
                        <Eye className="w-3.5 h-3.5 inline mr-1" /> View
                      </button>
                      {!ex.papers_ready && ex.status === 'draft' && (
                        <button
                          onClick={() => openExamDetails(ex, false, 'progress')}
                          className="rounded-lg bg-violet-600 text-white hover:bg-violet-700 px-2.5 py-1 text-xs font-semibold"
                        >
                          <Sparkles className="w-3.5 h-3.5 inline mr-1" /> Prepare Papers
                        </button>
                      )}
                      {ex.status !== 'draft' && (
                        <button
                          onClick={() => handleDownloadCodesExcel(ex)}
                          className="rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100 px-2.5 py-1 text-xs font-semibold"
                          title="Download Student Exam Codes (Excel)"
                        >
                          <FileSpreadsheet className="w-3.5 h-3.5 inline mr-1" /> Excel Codes
                        </button>
                      )}
                      <button
                        onClick={() => openMonitoring(ex)}
                        className="rounded-lg bg-slate-100 dark:bg-slate-800 px-2 py-1 text-xs font-semibold"
                      >
                        <Activity className="w-3.5 h-3.5 inline" /> Proctor
                      </button>
                      <button
                        onClick={() => navigate(`/admin/reports?examId=${ex.id}`)}
                        className="rounded-lg bg-indigo-50 text-indigo-700 hover:bg-indigo-100 px-2 py-1 text-xs font-semibold"
                      >
                        <FileBarChart2 className="w-3.5 h-3.5 inline" /> Reports
                      </button>
                      <button
                        onClick={() => openEdit(ex)}
                        className="rounded-lg bg-slate-100 dark:bg-slate-800 px-2 py-1 text-xs font-semibold"
                      >
                        <Edit3 className="w-3.5 h-3.5 inline" /> Edit
                      </button>
                      {ex.status === 'draft' && (
                        <button
                          onClick={() => transitionStatus(ex, 'scheduled')}
                          disabled={!ex.papers_ready}
                          title={
                            ex.papers_ready
                              ? 'Publish exam and generate unique student codes'
                              : 'Generate Question Papers for all assigned students before publishing'
                          }
                          className="rounded-lg bg-indigo-600 text-white px-2.5 py-1 text-xs font-semibold disabled:opacity-40"
                        >
                          Publish
                        </button>
                      )}
                      {ex.status === 'scheduled' && (
                        <button
                          onClick={() => transitionStatus(ex, 'live')}
                          className="rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-xs font-semibold"
                        >
                          <Play className="w-3 h-3 inline" /> Live
                        </button>
                      )}
                      {(ex.status === 'live' || ex.status === 'active') && (
                        <button
                          onClick={() => transitionStatus(ex, 'completed')}
                          className="rounded-lg bg-slate-800 text-white px-2.5 py-1 text-xs font-semibold"
                        >
                          Complete
                        </button>
                      )}
                      {ex.status !== 'draft' && (
                        <button
                          onClick={async () => {
                            try {
                              await apiRequest(`/admin/exams/${ex.id}/release-results?released=${!ex.results_released}`, {
                                method: 'POST',
                              });
                              showToast(
                                !ex.results_released ? `Published results for "${ex.title}".` : `Results hidden for "${ex.title}".`,
                                'success',
                              );
                              loadAll();
                            } catch (err: any) {
                              showToast(err.message, 'error');
                            }
                          }}
                          className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                            ex.results_released
                              ? 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                              : 'bg-amber-50 text-amber-800 hover:bg-amber-100'
                          }`}
                          title="Publish or hide results on student dashboards"
                        >
                          {ex.results_released ? 'Results Published' : 'Publish Results'}
                        </button>
                      )}
                      {ex.status !== 'completed' && ex.status !== 'cancelled' && (
                        <button
                          onClick={() => transitionStatus(ex, 'cancelled')}
                          className="rounded-lg bg-rose-50 text-rose-700 px-2 py-1 text-xs font-semibold"
                          title="Cancel Examination"
                        >
                          <XCircle className="w-3.5 h-3.5 inline" />
                        </button>
                      )}
                      <button
                        onClick={() => setPendingArchive(ex)}
                        className="rounded-lg border border-rose-200 dark:border-rose-900 bg-rose-50/70 text-rose-700 hover:bg-rose-100 px-2 py-1 text-xs font-semibold"
                        title="Archive Exam"
                      >
                        <Archive className="w-3.5 h-3.5 inline mr-1" /> Archive
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
            {exams.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                  No examinations created yet. Click &ldquo;Create Smart Exam&rdquo; to build and pre-generate an AI-powered assessment.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Create / Edit Smart Exam Modal */}
      <Modal
        open={showModal}
        onClose={() => setShowModal(false)}
        size="3xl"
        busy={submittingExam}
        onSubmit={(e) => saveExam(e, false)}
        title={
          <span className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-indigo-600 shrink-0" />
            {editing ? 'Update Examination' : 'Create Smart Pre-Generated Examination'}
          </span>
        }
        subtitle="Step 1: Configure syllabus & students -> Step 2: Pre-generate shared bank & student papers -> Step 3: Publish & export Excel codes."
        footer={
          <>
            <button
              type="button"
              disabled={submittingExam}
              onClick={() => setShowModal(false)}
              className="rounded-xl border border-slate-200 dark:border-slate-700 px-4 py-2 text-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submittingExam || !scheduleValidation.valid}
              className="rounded-xl bg-slate-800 hover:bg-slate-700 text-white px-4 py-2 text-sm font-semibold disabled:opacity-40"
            >
              {editing ? 'Save Changes' : 'Save as Draft'}
            </button>
            {!editing && (
              <button
                type="button"
                disabled={submittingExam || !scheduleValidation.valid}
                onClick={(e) => saveExam(e, true)}
                className="rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 text-sm font-semibold disabled:opacity-40"
              >
                Save &amp; Prepare Question Papers
              </button>
            )}
          </>
        }
      >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold">Exam Name *</label>
                  <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Python Mid-Term Assessment" className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="text-xs font-semibold">Subject / Course *</label>
                  <input required value={form.course_name} onChange={(e) => setForm({ ...form, course_name: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
                </div>
              </div>

              {/* Strict Student-Wise & Multi-Batch Assignment */}
              <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-3.5 space-y-3 bg-slate-50/60 dark:bg-slate-800/40">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-bold uppercase text-slate-700 dark:text-slate-200">
                      Assign Students &amp; Batches
                    </h3>
                    <p className="text-[11px] text-slate-500">
                      Examinations stay hidden from unassigned students. Papers will be pre-generated for all assigned active students.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      disabled={form.batch_ids.length === 0}
                      onClick={selectAllInSelectedBatches}
                      className="rounded-lg bg-indigo-50 text-indigo-700 hover:bg-indigo-100 disabled:opacity-40 px-2.5 py-1 text-[11px] font-semibold"
                    >
                      Select All in Selected Batches
                    </button>
                    <button
                      type="button"
                      onClick={() => setForm((f) => ({ ...f, batch_ids: [], student_ids: [] }))}
                      className="rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-[11px] font-semibold text-slate-600 dark:text-slate-300"
                    >
                      Clear Selection
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
                  <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-2">
                    <div className="text-slate-500">Students in Batches</div>
                    <div className="text-sm font-bold">{studentsInSelectedBatchesCount}</div>
                  </div>
                  <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-2">
                    <div className="text-slate-500">Already Assigned</div>
                    <div className="text-sm font-bold text-indigo-600">{alreadyAssignedCount}</div>
                  </div>
                  <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-2">
                    <div className="text-slate-500">Newly Selected</div>
                    <div className="text-sm font-bold text-emerald-600">{newlySelectedCount}</div>
                  </div>
                  <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-2">
                    <div className="text-slate-500">Total Eligible</div>
                    <div className="text-sm font-bold">{totalEligibleCount}</div>
                  </div>
                </div>

                <div>
                  <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-300 block mb-1">
                    Select Batch(es)
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {batches.map((b) => {
                      const checked = form.batch_ids.includes(b.id);
                      return (
                        <label
                          key={b.id}
                          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs cursor-pointer transition ${
                            checked
                              ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-200'
                              : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900'
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => toggleBatchSelection(b.id, e.target.checked)}
                          />
                          <span>{b.name} ({b.student_count})</span>
                        </label>
                      );
                    })}
                    {batches.length === 0 && <span className="text-xs text-slate-400">No batches available.</span>}
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                      Individual Students ({form.student_ids.length} selected)
                    </label>
                    <input
                      type="text"
                      value={studentSearch}
                      onChange={(e) => setStudentSearch(e.target.value)}
                      placeholder="Filter students by name, code, email..."
                      className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1 text-xs w-full sm:w-60"
                    />
                  </div>
                  <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-2.5 max-h-40 overflow-y-auto overscroll-contain grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-xs">
                    {students
                      .filter((st) => st.is_active)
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
                        <label key={st.id} className="flex items-center gap-2 cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800 px-1.5 py-1 rounded">
                          <input
                            type="checkbox"
                            checked={form.student_ids.includes(st.id)}
                            onChange={(e) => {
                              setForm((f) => ({
                                ...f,
                                student_ids: e.target.checked
                                  ? [...f.student_ids, st.id]
                                  : f.student_ids.filter((id) => id !== st.id),
                              }));
                            }}
                          />
                          <span className="truncate">{st.full_name} ({st.student_code})</span>
                        </label>
                      ))}
                  </div>
                </div>

                {form.student_ids.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 max-h-20 overflow-y-auto pt-1">
                    {form.student_ids.map((sid) => {
                      const st = students.find((s) => s.id === sid);
                      if (!st) return null;
                      return (
                        <span
                          key={sid}
                          className="inline-flex items-center gap-1 rounded-full bg-indigo-100 dark:bg-indigo-950 text-indigo-800 dark:text-indigo-200 px-2.5 py-0.5 text-[11px] font-medium"
                        >
                          {st.full_name}
                          <button
                            type="button"
                            onClick={() =>
                              setForm((f) => ({ ...f, student_ids: f.student_ids.filter((id) => id !== sid) }))
                            }
                            aria-label={`Remove ${st.full_name}`}
                            className="hover:text-rose-600"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </span>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Syllabus & Reference Study Material */}
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800/50 p-3.5 space-y-3 border border-slate-200 dark:border-slate-700">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-xs font-bold uppercase text-slate-600 dark:text-slate-300">
                    Syllabus Topics &amp; Reference Study Material
                  </label>
                  <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg bg-indigo-50 text-indigo-700 px-3 py-1 text-xs font-semibold hover:bg-indigo-100">
                    <FileUp className="w-3.5 h-3.5" />
                    {uploadingDoc ? 'Parsing Document...' : 'Upload Syllabus PDF / DOCX / TXT'}
                    <input type="file" accept=".pdf,.docx,.txt,.md" className="hidden" onChange={handleSyllabusDocUpload} />
                  </label>
                </div>
                <input
                  value={form.syllabus_topics_text}
                  onChange={(e) => setForm({ ...form, syllabus_topics_text: e.target.value })}
                  placeholder="Comma-separated topics (e.g. Variables, Loops, Functions, Dictionaries)"
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
                />
                <textarea
                  rows={2}
                  value={form.syllabus_text}
                  onChange={(e) => setForm({ ...form, syllabus_text: e.target.value })}
                  placeholder="Optional extracted syllabus document text..."
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs"
                />
                <textarea
                  rows={2}
                  value={form.reference_study_material}
                  onChange={(e) => setForm({ ...form, reference_study_material: e.target.value })}
                  placeholder="Reference Study Material / Key Definitions / Code Examples (AI strictly stays inside this syllabus scope)..."
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs"
                />
              </div>

              {/* IST Schedule & Marks */}
              <div className="space-y-2">
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                  <div>
                    <label className="text-xs font-semibold">Exam Date (IST)</label>
                    <input type="date" required value={form.exam_date} onChange={(e) => setForm({ ...form, exam_date: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-2 text-xs" />
                  </div>
                  <div>
                    <label className="text-xs font-semibold">Start Time (IST)</label>
                    <input type="time" required value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-2 text-xs" />
                  </div>
                  <div>
                    <label className="text-xs font-semibold">End Time (IST)</label>
                    <input type="time" required value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-2 text-xs" />
                  </div>
                  <div>
                    <label className="text-xs font-semibold">Duration (Mins)</label>
                    <input type="number" min={5} required value={form.duration_minutes} onChange={(e) => setForm({ ...form, duration_minutes: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-2 text-xs" />
                  </div>
                  <div>
                    <label className="text-xs font-semibold">Total Marks</label>
                    <input type="number" min={1} required value={form.total_marks} onChange={(e) => setForm({ ...form, total_marks: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-2 text-xs" />
                  </div>
                </div>
                <div className={`text-xs px-3 py-1.5 rounded-xl flex items-center gap-2 ${scheduleValidation.valid ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950/40 dark:text-indigo-300' : 'bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300'}`}>
                  <Clock className="w-3.5 h-3.5 shrink-0" />
                  {scheduleValidation.valid ? (
                    <span>
                      <strong>Timezone: Asia/Kolkata (IST)</strong> — Latest Student Start Time:{' '}
                      <strong className="font-mono">{scheduleValidation.latestStart} IST</strong> (End Time minus {form.duration_minutes} mins)
                    </span>
                  ) : (
                    <span>{scheduleValidation.message}</span>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                <div>
                  <label className="text-xs font-semibold">Passing % (Marks: {((form.total_marks * form.passing_percentage) / 100).toFixed(1)})</label>
                  <input type="number" min={0} max={100} value={form.passing_percentage} onChange={(e) => setForm({ ...form, passing_percentage: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
                </div>
                <div>
                  <label className="text-xs font-semibold">Preferred Pre-Gen AI Provider</label>
                  <select value={form.selected_ai_provider} onChange={(e) => setForm({ ...form, selected_ai_provider: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-xs">
                    <option value="">Auto Priority / Failover Chain</option>
                    {aiProviders
                      .filter((p) => p.is_enabled)
                      .map((p) => (
                        <option key={p.provider} value={p.provider}>
                          {p.display_name} ({p.model_name})
                        </option>
                      ))}
                  </select>
                </div>
                <div>
                  <label className="text-xs font-semibold">Bank Reserve Ratio ({form.paper_reserve_ratio}x)</label>
                  <input
                    type="number"
                    min={1}
                    max={3}
                    step={0.1}
                    value={form.paper_reserve_ratio}
                    onChange={(e) => setForm({ ...form, paper_reserve_ratio: Number(e.target.value) })}
                    className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-xs"
                  />
                </div>
              </div>

              {/* Strictly 3 Supported Question Types */}
              <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-3.5 space-y-3">
                <div className="flex justify-between items-center text-xs">
                  <span className="font-bold uppercase text-slate-600 dark:text-slate-300">
                    Question Type Distribution (Strictly 3 Core Types)
                  </span>
                  <span className="font-bold text-indigo-600">Total Questions: {totalQuestionCount}</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  <label>MCQ Count
                    <input
                      type="number"
                      min={0}
                      value={form.mcq_count}
                      onChange={(e) => {
                        const val = Math.max(0, Number(e.target.value));
                        const nextTotal = val + Number(form.output_count || 0) + Number(form.coding_count || 0);
                        const d = distributeDifficultyCounts(nextTotal, form.easy_pct, form.medium_pct, form.hard_pct);
                        setForm({ ...form, mcq_count: val, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard });
                      }}
                      className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5"
                    />
                  </label>
                  <label>Output Prediction Count
                    <input
                      type="number"
                      min={0}
                      value={form.output_count}
                      onChange={(e) => {
                        const val = Math.max(0, Number(e.target.value));
                        const nextTotal = Number(form.mcq_count || 0) + val + Number(form.coding_count || 0);
                        const d = distributeDifficultyCounts(nextTotal, form.easy_pct, form.medium_pct, form.hard_pct);
                        setForm({ ...form, output_count: val, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard });
                      }}
                      className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5"
                    />
                  </label>
                  <label>Programming / Coding Count
                    <input
                      type="number"
                      min={0}
                      value={form.coding_count}
                      onChange={(e) => {
                        const val = Math.max(0, Number(e.target.value));
                        const nextTotal = Number(form.mcq_count || 0) + Number(form.output_count || 0) + val;
                        const d = distributeDifficultyCounts(nextTotal, form.easy_pct, form.medium_pct, form.hard_pct);
                        setForm({ ...form, coding_count: val, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard });
                      }}
                      className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5"
                    />
                  </label>
                </div>

                <div className="pt-2 border-t border-slate-100 dark:border-slate-800 space-y-2.5">
                  <div className="flex flex-wrap justify-between items-center gap-2 text-xs">
                    <span className="font-semibold">Difficulty Percentages &amp; Quotas (Easy + Medium + Hard = {difficultySum})</span>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          const d = distributeDifficultyCounts(totalQuestionCount, 100, 0, 0);
                          setForm({ ...form, easy_pct: 100, medium_pct: 0, hard_pct: 0, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard, difficulty: 'easy' });
                        }}
                        className="rounded-lg bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 px-2.5 py-1 text-[11px] font-semibold hover:bg-emerald-100"
                      >
                        Beginner (100% Easy)
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          const d = distributeDifficultyCounts(totalQuestionCount, 70, 30, 0);
                          setForm({ ...form, easy_pct: 70, medium_pct: 30, hard_pct: 0, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard, difficulty: 'mixed' });
                        }}
                        className="rounded-lg bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 px-2.5 py-1 text-[11px] font-semibold hover:bg-indigo-100"
                      >
                        First-Time Standard (70/30/0)
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          const d = distributeDifficultyCounts(totalQuestionCount, 20, 50, 30);
                          setForm({ ...form, easy_pct: 20, medium_pct: 50, hard_pct: 30, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard, difficulty: 'mixed' });
                        }}
                        className="rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 px-2.5 py-1 text-[11px] font-semibold hover:bg-slate-200"
                      >
                        Balanced (20/50/30)
                      </button>
                      {difficultySum > 0 && difficultySum !== totalQuestionCount && (
                        <span className="text-rose-600 font-semibold">Must equal {totalQuestionCount}</span>
                      )}
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-3 text-xs">
                    <label>Easy %
                      <input
                        type="number"
                        min={0}
                        max={100}
                        value={form.easy_pct}
                        onChange={(e) => {
                          const p = Math.max(0, Math.min(100, Number(e.target.value)));
                          const d = distributeDifficultyCounts(totalQuestionCount, p, form.medium_pct, form.hard_pct);
                          setForm({ ...form, easy_pct: p, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard });
                        }}
                        className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1"
                      />
                    </label>
                    <label>Medium %
                      <input
                        type="number"
                        min={0}
                        max={100}
                        value={form.medium_pct}
                        onChange={(e) => {
                          const p = Math.max(0, Math.min(100, Number(e.target.value)));
                          const d = distributeDifficultyCounts(totalQuestionCount, form.easy_pct, p, form.hard_pct);
                          setForm({ ...form, medium_pct: p, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard });
                        }}
                        className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1"
                      />
                    </label>
                    <label>Hard %
                      <input
                        type="number"
                        min={0}
                        max={100}
                        value={form.hard_pct}
                        onChange={(e) => {
                          const p = Math.max(0, Math.min(100, Number(e.target.value)));
                          const d = distributeDifficultyCounts(totalQuestionCount, form.easy_pct, form.medium_pct, p);
                          setForm({ ...form, hard_pct: p, easy_count: d.easy, medium_count: d.medium, hard_count: d.hard });
                        }}
                        className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1"
                      />
                    </label>
                  </div>
                  <div className="grid grid-cols-3 gap-3 text-xs">
                    <label>Easy Count
                      <input type="number" min={0} value={form.easy_count} onChange={(e) => setForm({ ...form, easy_count: Number(e.target.value) })} className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5" />
                    </label>
                    <label>Medium Count
                      <input type="number" min={0} value={form.medium_count} onChange={(e) => setForm({ ...form, medium_count: Number(e.target.value) })} className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5" />
                    </label>
                    <label>Hard Count
                      <input type="number" min={0} value={form.hard_count} onChange={(e) => setForm({ ...form, hard_count: Number(e.target.value) })} className="mt-1 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5" />
                    </label>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <label>Proctoring Warning Threshold
                  <input type="number" min={1} max={50} value={form.warning_threshold} onChange={(e) => setForm({ ...form, warning_threshold: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2" />
                </label>
                <label>Max Exam Token Budget
                  <input
                    type="number"
                    min={5000}
                    placeholder="Default 200,000"
                    value={form.max_tokens_budget}
                    onChange={(e) => setForm({ ...form, max_tokens_budget: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2"
                  />
                </label>
                <label>Max Tokens / Student
                  <input
                    type="number"
                    min={1000}
                    max={100000}
                    value={form.max_tokens_per_student}
                    onChange={(e) => setForm({ ...form, max_tokens_per_student: Number(e.target.value) })}
                    className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2"
                  />
                </label>
              </div>

              <div>
                <label className="text-xs font-semibold">Exam Instructions</label>
                <textarea rows={2} value={form.instructions} onChange={(e) => setForm({ ...form, instructions: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
              </div>

              <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-3.5 space-y-2.5">
                <div className="text-xs font-bold uppercase text-slate-600 dark:text-slate-300">
                  Exam Delivery &amp; AI Proctoring Controls
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.randomize_questions} onChange={(e) => setForm({ ...form, randomize_questions: e.target.checked })} /> Randomize Questions</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.randomize_options} onChange={(e) => setForm({ ...form, randomize_options: e.target.checked })} /> Randomize Options</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.allow_navigation} onChange={(e) => setForm({ ...form, allow_navigation: e.target.checked })} /> Free Navigation</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.results_released} onChange={(e) => setForm({ ...form, results_released: e.target.checked })} /> Release Results</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.require_camera_proctoring} onChange={(e) => setForm({ ...form, require_camera_proctoring: e.target.checked })} /> Camera AI Proctoring</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.require_fullscreen} onChange={(e) => setForm({ ...form, require_fullscreen: e.target.checked })} /> Require Fullscreen</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.monitor_tab_switch} onChange={(e) => setForm({ ...form, monitor_tab_switch: e.target.checked })} /> Tab Switch Monitor</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.detect_multiple_faces} onChange={(e) => setForm({ ...form, detect_multiple_faces: e.target.checked })} /> Multiple Faces Alert</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.detect_no_face} onChange={(e) => setForm({ ...form, detect_no_face: e.target.checked })} /> No-Face Absence Alert</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.require_microphone} onChange={(e) => setForm({ ...form, require_microphone: e.target.checked })} /> Require Microphone</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.capture_evidence} onChange={(e) => setForm({ ...form, capture_evidence: e.target.checked })} /> Capture Evidence</label>
                </div>
                {form.monitor_tab_switch && (
                  <div className="pt-1 text-xs flex flex-wrap items-center gap-2">
                    <label className="font-medium">Max Tab Switches (1st = Final Warning, Nth = Auto-End):</label>
                    <input
                      type="number"
                      min={1}
                      max={10}
                      value={form.max_tab_switches}
                      onChange={(e) => setForm({ ...form, max_tab_switches: Math.max(1, Number(e.target.value) || 2) })}
                      className="w-20 rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2 py-1"
                    />
                  </div>
                )}
                {form.capture_evidence && (
                  <div className="pt-1 text-xs flex items-center gap-2">
                    <label className="font-medium">Evidence Retention (Days):</label>
                    <input
                      type="number"
                      min={1}
                      max={365}
                      value={form.evidence_retention_days}
                      onChange={(e) => setForm({ ...form, evidence_retention_days: Number(e.target.value) })}
                      className="w-24 rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2 py-1"
                    />
                  </div>
                )}
              </div>
      </Modal>

      {/* 7-Section Comprehensive Exam Workspace Modal */}
      <Modal
        open={Boolean(viewExam)}
        onClose={() => setViewExam(null)}
        size="6xl"
        bodyClassName="space-y-5"
        title={
          viewExam ? (
            <span className="flex flex-wrap items-center gap-2">
              <span>{viewExam.title}</span>
              <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold uppercase ${viewExam.papers_ready ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'}`}>
                {viewExam.papers_ready ? 'Papers Ready' : 'Papers Pending'}
              </span>
            </span>
          ) : null
        }
        subtitle={
          viewExam
            ? `${viewExam.course_name} • ${viewExam.exam_date} (${viewExam.start_time.slice(0, 5)}–${viewExam.end_time.slice(0, 5)} IST) • Latest Start: ${
                viewExam.latest_start_time?.slice(0, 5) ||
                formatMinutesHHMM(parseTimeMinutes(viewExam.end_time.slice(0, 5)) - viewExam.duration_minutes)
              } IST`
            : undefined
        }
        headerExtra={
          viewExam && viewExam.status === 'draft' ? (
            <button
              type="button"
              disabled={!genStatus?.papers_ready && !viewExam.papers_ready}
              onClick={() => transitionStatus(viewExam, 'scheduled')}
              className="rounded-xl bg-indigo-600 text-white px-3 py-1.5 text-xs font-semibold disabled:opacity-40"
            >
              Publish Exam
            </button>
          ) : null
        }
        subheader={
          viewExam ? (
            <div className="flex flex-wrap gap-1.5 text-xs">
              {(
                [
                  { id: 'config', label: '1. Configuration', icon: ClipboardList },
                  { id: 'students', label: '2. Assigned Students', icon: Users },
                  { id: 'bank', label: '3. Question Bank', icon: Layers },
                  { id: 'papers', label: '4. Generated Papers', icon: FileText },
                  { id: 'progress', label: '5. Generation Progress', icon: Cpu },
                  { id: 'codes', label: '6. Access Codes & Excel', icon: KeyRound },
                  { id: 'reports', label: '7. Examination Reports', icon: BarChart3 },
                ] as const
              ).map((tab) => {
                const Icon = tab.icon;
                const active = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => {
                      setActiveTab(tab.id);
                      fetchWorkspaceSection(viewExam, tab.id);
                    }}
                    className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-semibold transition ${
                      active
                        ? 'bg-indigo-600 text-white'
                        : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" /> {tab.label}
                  </button>
                );
              })}
            </div>
          ) : null
        }
        footer={
          <button
            type="button"
            onClick={() => setViewExam(null)}
            className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium"
          >
            Close
          </button>
        }
      >
        {viewExam && (
          <>

            {/* Section 1: Exam Configuration */}
            {activeTab === 'config' && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs bg-slate-50 dark:bg-slate-800/60 p-4 rounded-xl">
                  <div><strong>Course:</strong> {viewExam.course_name}</div>
                  <div><strong>Status:</strong> <span className="capitalize">{viewExam.status}</span></div>
                  <div><strong>Timezone:</strong> Asia/Kolkata (IST)</div>
                  <div><strong>Availability Window:</strong> {viewExam.exam_date} ({viewExam.start_time.slice(0, 5)} - {viewExam.end_time.slice(0, 5)})</div>
                  <div><strong>Latest Start Time:</strong> {viewExam.latest_start_time?.slice(0, 5) || formatMinutesHHMM(parseTimeMinutes(viewExam.end_time.slice(0, 5)) - viewExam.duration_minutes)} IST</div>
                  <div><strong>Duration:</strong> {viewExam.duration_minutes} mins</div>
                  <div><strong>Total Marks:</strong> {viewExam.total_marks} (Pass {viewExam.passing_marks})</div>
                  <div><strong>Difficulty:</strong> E:{viewExam.easy_count} / M:{viewExam.medium_count} / H:{viewExam.hard_count}</div>
                  <div><strong>Bank Version:</strong> v{viewExam.question_bank_version ?? 1}</div>
                  <div className="col-span-2 sm:col-span-3"><strong>Syllabus Topics:</strong> {(viewExam.syllabus_topics || []).join(', ')}</div>
                  <div className="col-span-2 sm:col-span-3">
                    <strong>Question Distribution:</strong> MCQ {viewExam.mcq_count} • Output Prediction {viewExam.output_count} • Coding {viewExam.coding_count}
                  </div>
                  {viewExam.reference_study_material && (
                    <div className="col-span-2 sm:col-span-3">
                      <strong>Reference Study Material:</strong>
                      <p className="mt-1 whitespace-pre-wrap text-slate-600 dark:text-slate-300">{viewExam.reference_study_material}</p>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Section 2: Assigned Students */}
            {activeTab === 'students' && (
              <div className="space-y-3">
                {!assignmentsData ? (
                  <p className="text-xs text-slate-400">Loading assigned students...</p>
                ) : (
                  <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50 dark:bg-slate-800 text-left">
                        <tr>
                          <th className="p-2.5">Student</th>
                          <th className="p-2.5">Code Status</th>
                          <th className="p-2.5">Prepared Paper</th>
                          <th className="p-2.5">Attempt Status</th>
                          <th className="p-2.5">Warnings</th>
                          <th className="p-2.5 text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {(assignmentsData.allocations || []).map((row: any) => (
                          <tr key={row.student_id}>
                            <td className="p-2.5 font-medium">{row.student_name} ({row.student_code})</td>
                            <td className="p-2.5">
                              {row.access_code_used
                                ? 'Used'
                                : row.access_code_issued && row.access_code_active === false
                                ? 'Revoked'
                                : row.access_code_issued
                                ? 'Issued'
                                : 'Not Issued'}
                            </td>
                            <td className="p-2.5">
                              {row.questions_generated > 0 ? `${row.questions_generated} Qs Ready` : 'Pending Pre-Gen'}
                            </td>
                            <td className="p-2.5 capitalize">{String(row.attempt_status || 'not_started').replace('_', ' ')}</td>
                            <td className="p-2.5">{row.warning_count}</td>
                            <td className="p-2.5 text-right space-x-2">
                              {!row.access_code_used && row.access_code_issued && row.access_code_active !== false && (
                                <button onClick={() => revokeStudentCode(viewExam, row.student_id)} className="text-rose-600 font-semibold hover:underline">Revoke</button>
                              )}
                              {!row.access_code_used && (
                                <button onClick={() => requestRegenerateStudentCode(viewExam, row.student_id, row.student_name)} className="text-indigo-600 font-semibold hover:underline">Regenerate Code</button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* Section 3: Question Bank Preview & Regenerate Question */}
            {activeTab === 'bank' && (
              <div className="space-y-3">
                <div className="flex justify-between items-center text-xs">
                  <span className="font-bold text-slate-700 dark:text-slate-200">
                    Validated Question Bank ({questionBank.length} question(s))
                  </span>
                  <button
                    type="button"
                    onClick={() => fetchWorkspaceSection(viewExam, 'bank')}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1 font-semibold"
                  >
                    <RefreshCw className="w-3 h-3" /> Refresh
                  </button>
                </div>
                {questionBank.length === 0 ? (
                  <p className="text-xs text-slate-400 py-6 text-center">
                    No Question Bank items generated yet. Open &ldquo;5. Generation Progress&rdquo; to pre-generate papers.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {questionBank.map((q: any, idx: number) => (
                      <div key={q.id} className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 text-xs space-y-2">
                        <div className="flex flex-wrap justify-between items-center gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-bold">Q{idx + 1}</span>
                            <span className="px-2 py-0.5 rounded bg-indigo-100 text-indigo-700 font-semibold uppercase">{q.question_type}</span>
                            <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 capitalize">{q.difficulty}</span>
                            <span className="text-slate-500">{q.topic} • {q.marks} marks • Used in {q.paper_usage_count} paper(s)</span>
                          </div>
                          <button
                            type="button"
                            disabled={regeneratingQId === q.id}
                            onClick={() => handleRegenerateBankQuestion(q.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 text-indigo-600 hover:bg-indigo-50 px-2.5 py-1 font-semibold disabled:opacity-50"
                          >
                            <RefreshCw className={`w-3 h-3 ${regeneratingQId === q.id ? 'animate-spin' : ''}`} />
                            {regeneratingQId === q.id ? 'Regenerating...' : 'Regenerate Question'}
                          </button>
                        </div>
                        <p className="font-medium text-slate-900 dark:text-white whitespace-pre-wrap">{q.question_text}</p>
                        {q.code_snippet && (
                          <pre className="rounded-lg bg-slate-900 text-slate-100 p-2.5 font-mono overflow-x-auto">{q.code_snippet}</pre>
                        )}
                        {Array.isArray(q.options) && q.options.length > 0 && (
                          <ul className="list-disc pl-5 space-y-0.5">
                            {q.options.map((opt: string, oi: number) => (
                              <li key={oi} className={opt === q.correct_answer ? 'text-emerald-600 font-bold' : 'text-slate-600 dark:text-slate-300'}>
                                {opt} {opt === q.correct_answer ? '(Correct Answer)' : ''}
                              </li>
                            ))}
                          </ul>
                        )}
                        {q.correct_answer && (!Array.isArray(q.options) || q.options.length === 0) && (
                          <div className="text-emerald-600 font-mono">Expected Answer: {q.correct_answer}</div>
                        )}
                        {q.reference_solution && (
                          <details className="text-[11px]">
                            <summary className="cursor-pointer font-semibold text-indigo-600">View Verified Reference Solution &amp; Constraints</summary>
                            {q.constraints && <p className="mt-1 text-slate-500">Constraints: {q.constraints}</p>}
                            <pre className="mt-1 rounded-lg bg-slate-900 text-emerald-300 p-2 font-mono overflow-x-auto">{q.reference_solution}</pre>
                          </details>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Section 4: Generated Student Papers & Paper Preview */}
            {activeTab === 'papers' && (
              <div className="space-y-4">
                <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
                  <table className="w-full text-xs">
                    <thead className="bg-slate-50 dark:bg-slate-800 text-left">
                      <tr>
                        <th className="p-2.5">Student</th>
                        <th className="p-2.5">Version</th>
                        <th className="p-2.5">Questions / Marks</th>
                        <th className="p-2.5">Status</th>
                        <th className="p-2.5">Lock</th>
                        <th className="p-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {studentPapers.map((p: any) => (
                        <tr key={p.paper_id}>
                          <td className="p-2.5 font-medium">{p.student_name} ({p.student_code})</td>
                          <td className="p-2.5 font-mono">v{p.paper_version} (Bank v{p.question_bank_version})</td>
                          <td className="p-2.5">{p.question_count} Qs • {p.total_marks} Marks</td>
                          <td className="p-2.5">
                            <span className={`px-2 py-0.5 rounded-full font-semibold ${p.status === 'ready' ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'}`}>
                              {p.status}
                            </span>
                          </td>
                          <td className="p-2.5">
                            {p.attempt_started ? (
                              <span className="text-amber-600 font-semibold">Locked ({p.attempt_status})</span>
                            ) : (
                              <span className="text-slate-400">Editable</span>
                            )}
                          </td>
                          <td className="p-2.5 text-right space-x-2">
                            <button
                              type="button"
                              onClick={() => handlePreviewStudentPaper(p.paper_id)}
                              className="text-indigo-600 font-semibold hover:underline"
                            >
                              Preview Paper
                            </button>
                            <button
                              type="button"
                              disabled={p.attempt_started || regeneratingStudentId === p.student_id}
                              onClick={() => handleRegenerateStudentPaper(p.student_id)}
                              className="text-violet-600 font-semibold hover:underline disabled:opacity-40"
                            >
                              {regeneratingStudentId === p.student_id ? 'Regenerating...' : 'Regenerate Paper'}
                            </button>
                          </td>
                        </tr>
                      ))}
                      {studentPapers.length === 0 && (
                        <tr>
                          <td colSpan={6} className="p-4 text-center text-slate-400">
                            No student papers generated yet.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>

                {previewPaper && (
                  <div className="rounded-xl border border-indigo-200 dark:border-indigo-800 bg-indigo-50/30 dark:bg-indigo-950/20 p-4 space-y-3">
                    <div className="flex justify-between items-center">
                      <h4 className="text-xs font-bold">
                        Paper Preview — {previewPaper.student_name} ({previewPaper.student_code}) • v{previewPaper.paper_version}
                      </h4>
                      <button type="button" onClick={() => setPreviewPaper(null)} className="text-xs text-slate-500">Close Preview</button>
                    </div>
                    <div className="space-y-2 text-xs">
                      {(previewPaper.questions || []).map((q: any) => (
                        <div key={q.question_id} className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-3">
                          <div className="font-bold">
                            {q.question_order}. [{q.question_type}] ({q.difficulty}, {q.marks}m) — {q.topic}
                          </div>
                          <p className="mt-1 whitespace-pre-wrap">{q.question_text}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Section 5: Live Generation Progress & Logs */}
            {activeTab === 'progress' && (
              <div className="space-y-4">
                <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 flex flex-wrap items-end justify-between gap-3 bg-slate-50/70 dark:bg-slate-800/40">
                  <div className="flex flex-wrap items-end gap-3 text-xs">
                    <div>
                      <label className="font-semibold block mb-1">Provider Override</label>
                      <select
                        value={genProviderOverride}
                        onChange={(e) => setGenProviderOverride(e.target.value)}
                        className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5"
                      >
                        <option value="">Auto Primary -&gt; Fallback Chain</option>
                        {aiProviders
                          .filter((p) => p.is_enabled)
                          .map((p) => (
                            <option key={p.provider} value={p.provider}>
                              {p.display_name} ({p.model_name})
                            </option>
                          ))}
                      </select>
                    </div>
                    <div>
                      <label className="font-semibold block mb-1">Bank Reserve Ratio</label>
                      <input
                        type="number"
                        min={1}
                        max={3}
                        step={0.1}
                        value={genReserveOverride}
                        onChange={(e) => setGenReserveOverride(Number(e.target.value))}
                        className="w-24 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={triggeringGen || genStatus?.status === 'running'}
                      onClick={() => handleGenerationAction('bank')}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-3.5 py-2 text-xs font-semibold disabled:opacity-50"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      Generate Question Bank
                    </button>
                    <button
                      type="button"
                      disabled={triggeringGen || genStatus?.status === 'running' || (genStatus?.readiness?.total_missing ?? 0) === 0}
                      onClick={() => handleGenerationAction('missing')}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white px-3.5 py-2 text-xs font-semibold disabled:opacity-40"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                      Generate Missing Questions ({genStatus?.readiness?.total_missing ?? 0})
                    </button>
                    <button
                      type="button"
                      disabled={triggeringGen || genStatus?.status === 'running'}
                      onClick={() => handleGenerationAction('retry_failed')}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-300 hover:bg-amber-50 dark:hover:bg-amber-950/30 px-3 py-2 text-xs font-semibold disabled:opacity-40"
                    >
                      Retry Failed Categories
                    </button>
                    <button
                      type="button"
                      disabled={triggeringGen || genStatus?.status === 'running' || !genStatus?.readiness?.ready_for_papers}
                      onClick={() => handleGenerationAction('assemble')}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white px-3.5 py-2 text-xs font-semibold disabled:opacity-40"
                      title="Assemble student papers from validated bank without LLM calls"
                    >
                      Assemble Papers (DB Only)
                    </button>
                    <button
                      type="button"
                      disabled={triggeringGen || genStatus?.status === 'running'}
                      onClick={() => setConfirmFreshRegen(true)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-semibold disabled:opacity-50"
                    >
                      <RefreshCw className="w-3.5 h-3.5" /> Fresh Regenerate All
                    </button>
                    {genStatus?.status === 'running' && (
                      <button
                        type="button"
                        disabled={triggeringGen}
                        onClick={handleResetStuckJob}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-rose-300 dark:border-rose-700 text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/30 px-3 py-2 text-xs font-semibold disabled:opacity-50"
                        title="Unlock generation controls if the worker stopped or timed out"
                      >
                        Stop / Unlock Job
                      </button>
                    )}
                  </div>
                </div>

                {genStatus && (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800">
                        <div className="text-slate-500">Job Status</div>
                        <div className="text-sm font-bold capitalize mt-0.5">{genStatus.status}</div>
                      </div>
                      <div className="p-3 rounded-xl bg-indigo-50 dark:bg-indigo-950/40">
                        <div className="text-indigo-600">Validated Question Bank</div>
                        <div className="text-sm font-bold mt-0.5">
                          {genStatus.live_validated_questions ?? genStatus.questions_validated ?? 0} / {genStatus.total_required_bank_questions || 0}
                        </div>
                      </div>
                      <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40">
                        <div className="text-emerald-700">Student Papers Ready</div>
                        <div className="text-sm font-bold mt-0.5">
                          {genStatus.live_ready_papers ?? genStatus.papers_generated ?? 0} / {genStatus.live_assigned_students ?? genStatus.assigned_students_total ?? 0}
                        </div>
                      </div>
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800">
                        <div className="text-slate-500">Provider Used</div>
                        <div className="text-sm font-bold font-mono mt-0.5">{genStatus.provider_used || 'Pending'}</div>
                      </div>
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800">
                        <div className="text-slate-500">Tokens / Est. Cost</div>
                        <div className="text-sm font-bold font-mono mt-0.5">
                          {genStatus.total_tokens ?? 0} (${Number(genStatus.estimated_cost_usd || 0).toFixed(4)})
                        </div>
                      </div>
                    </div>

                    {genStatus.readiness && (
                      <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-3.5 space-y-3 bg-white dark:bg-slate-900 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="font-bold text-slate-800 dark:text-slate-100">
                            Question Bank Readiness by Category
                          </div>
                          <span
                            className={`px-2.5 py-0.5 rounded-full font-semibold ${
                              genStatus.readiness.bank_complete
                                ? 'bg-emerald-100 text-emerald-700'
                                : genStatus.readiness.ready_for_papers
                                ? 'bg-indigo-100 text-indigo-700'
                                : 'bg-amber-100 text-amber-800'
                            }`}
                          >
                            {genStatus.readiness.bank_complete
                              ? 'Bank Complete'
                              : genStatus.readiness.ready_for_papers
                              ? 'Paper Minimums Ready (Reserve Incomplete)'
                              : `Incomplete (${genStatus.readiness.total_missing} missing)`}
                          </span>
                        </div>

                        <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
                          <table className="w-full text-xs">
                            <thead className="bg-slate-50 dark:bg-slate-800 text-left">
                              <tr>
                                <th className="p-2">Question Type</th>
                                <th className="p-2">Required</th>
                                <th className="p-2">Generated</th>
                                <th className="p-2">Validated</th>
                                <th className="p-2">Duplicate</th>
                                <th className="p-2">Rejected</th>
                                <th className="p-2">Missing</th>
                                <th className="p-2">Status</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                              {Object.values(genStatus.readiness.categories || {}).map((cat: any) => (
                                <tr key={cat.question_type}>
                                  <td className="p-2 font-semibold">{cat.label}</td>
                                  <td className="p-2 font-mono">{cat.required}</td>
                                  <td className="p-2 font-mono">{cat.generated}</td>
                                  <td className="p-2 font-mono font-bold text-indigo-600">{cat.validated} / {cat.required}</td>
                                  <td className="p-2 font-mono text-amber-600">{cat.duplicate}</td>
                                  <td className="p-2 font-mono text-rose-600">{cat.rejected}</td>
                                  <td className="p-2 font-mono font-bold">{cat.missing}</td>
                                  <td className="p-2">
                                    <span
                                      className={`px-2 py-0.5 rounded-full text-[11px] font-semibold capitalize ${
                                        cat.status === 'complete'
                                          ? 'bg-emerald-100 text-emerald-700'
                                          : cat.status === 'incomplete'
                                          ? 'bg-amber-100 text-amber-800'
                                          : 'bg-slate-100 text-slate-600'
                                      }`}
                                    >
                                      {cat.status.replace('_', ' ')}
                                    </span>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>

                        {Array.isArray(genStatus.readiness.missing_summary) && genStatus.readiness.missing_summary.length > 0 && (
                          <div className="rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-amber-900 dark:text-amber-200">
                            <span>
                              <strong>Missing:</strong> {genStatus.readiness.missing_summary.join(', ')}
                            </span>
                            <button
                              type="button"
                              disabled={triggeringGen || genStatus?.status === 'running'}
                              onClick={() => handleGenerationAction('missing')}
                              className="rounded-lg bg-amber-600 hover:bg-amber-700 text-white px-2.5 py-1 text-[11px] font-semibold"
                            >
                              Generate Missing Questions
                            </button>
                          </div>
                        )}
                      </div>
                    )}

                    {genStatus.error_message && (
                      <div className="rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 p-3 text-xs text-rose-700 dark:text-rose-300">
                        {genStatus.error_message}
                      </div>
                    )}

                    {Array.isArray(genStatus.failed_students) && genStatus.failed_students.length > 0 && (
                      <div className="rounded-xl border border-amber-200 dark:border-amber-800 p-3 space-y-2 text-xs">
                        <div className="font-bold text-amber-700">
                          Pending / Failed Student Papers ({genStatus.failed_students.length})
                        </div>
                        <div className="max-h-32 overflow-y-auto space-y-1">
                          {genStatus.failed_students.map((fs: any) => (
                            <div key={fs.student_id} className="flex justify-between">
                              <span>{fs.student_name} ({fs.student_code})</span>
                              <span className="text-rose-600">{fs.reason}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}

                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-xs font-bold text-slate-600 dark:text-slate-300">Generation Logs</div>
                    {genStatus?.status === 'running' && (
                      <span className="text-[11px] text-indigo-600 dark:text-indigo-400 animate-pulse">
                        Calling AI provider & validating batch (updates every 2s)...
                      </span>
                    )}
                  </div>
                  {genLogs.length === 0 ? (
                    <p className="text-xs text-slate-400">No generation logs recorded yet.</p>
                  ) : (
                    <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
                      <table className="w-full text-xs">
                        <thead className="bg-slate-50 dark:bg-slate-800 text-left">
                          <tr>
                            <th className="p-2">Stage / Type</th>
                            <th className="p-2">Provider / Model</th>
                            <th className="p-2">Status</th>
                            <th className="p-2">Req / Val / Saved</th>
                            <th className="p-2">Dup / Rej</th>
                            <th className="p-2">Tokens</th>
                            <th className="p-2">Details</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                          {genLogs.map((lg: any) => (
                            <tr key={lg.id}>
                              <td className="p-2 font-mono">
                                {lg.stage}
                                {lg.question_type_target ? ` (${lg.question_type_target})` : ''}
                              </td>
                              <td className="p-2 font-mono">{lg.provider || '—'} • {lg.model || '—'}</td>
                              <td className="p-2">
                                <span
                                  className={`px-2 py-0.5 rounded-full font-semibold ${
                                    lg.status === 'success'
                                      ? 'bg-emerald-100 text-emerald-700'
                                      : lg.status === 'partial' || lg.status === 'warning' || lg.status === 'retry'
                                      ? 'bg-amber-100 text-amber-800'
                                      : 'bg-rose-100 text-rose-700'
                                  }`}
                                >
                                  {lg.batch_status || lg.status}
                                </span>
                              </td>
                              <td className="p-2 font-mono">
                                {lg.requested_count ?? 0} / {lg.validated_count ?? lg.questions_count ?? 0} / {lg.saved_count ?? lg.questions_count ?? 0}
                              </td>
                              <td className="p-2 font-mono text-[11px]">
                                {lg.duplicate_count ?? 0} / {lg.rejected_count ?? 0}
                              </td>
                              <td className="p-2 font-mono">{lg.total_tokens ?? 0}</td>
                              <td className="p-2 text-slate-600 dark:text-slate-300">{lg.message || '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Section 6: Exam Access Codes & Excel Distribution */}
            {activeTab === 'codes' && (
              <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 space-y-4">
                <div className="flex flex-wrap justify-between items-center gap-2">
                  <h3 className="text-sm font-bold flex items-center gap-1.5">
                    <KeyRound className="w-4 h-4 text-indigo-600" /> Exam Access Codes (Excel Export)
                  </h3>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={loadingCodes}
                      onClick={() => handleGenerateCodes(viewExam)}
                      className="inline-flex items-center gap-1 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-3 py-1.5 text-xs font-semibold disabled:opacity-50"
                    >
                      <KeyRound className="w-3.5 h-3.5" /> Generate Codes
                    </button>
                    <button
                      type="button"
                      disabled={!codesData || codesData.total_generated === 0}
                      onClick={() => handleDownloadCodesExcel(viewExam)}
                      className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-semibold disabled:opacity-40"
                    >
                      <Download className="w-3.5 h-3.5" /> Download Student Exam Codes (Excel)
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDownloadInstructionsPdf(viewExam)}
                      className="inline-flex items-center gap-1 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 px-3 py-1.5 text-xs font-semibold"
                    >
                      <FileText className="w-3.5 h-3.5" /> Download Student Instructions
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowStudentCodes((prev) => !prev)}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold"
                    >
                      <Eye className="w-3.5 h-3.5" /> {showStudentCodes ? 'Hide Student Codes' : 'View Student Codes'}
                    </button>
                  </div>
                </div>

                {loadingCodes && !codesData ? (
                  <p className="text-xs text-slate-400">Loading access code statistics...</p>
                ) : codesData ? (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-6 gap-2 text-xs">
                      <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800"><div className="text-slate-500">Eligible</div><div className="text-base font-bold">{codesData.total_eligible}</div></div>
                      <div className="p-2.5 rounded-lg bg-indigo-50 dark:bg-indigo-950/40"><div className="text-indigo-600">Generated</div><div className="text-base font-bold">{codesData.total_generated}</div></div>
                      <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/40"><div className="text-amber-700">Not Started</div><div className="text-base font-bold">{codesData.not_started}</div></div>
                      <div className="p-2.5 rounded-lg bg-sky-50 dark:bg-sky-950/40"><div className="text-sky-700">Started</div><div className="text-base font-bold">{codesData.started}</div></div>
                      <div className="p-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/40"><div className="text-emerald-700">Completed</div><div className="text-base font-bold">{codesData.completed}</div></div>
                      <div className="p-2.5 rounded-lg bg-rose-50 dark:bg-rose-950/40"><div className="text-rose-700">Revoked</div><div className="text-base font-bold">{codesData.revoked}</div></div>
                    </div>

                    {showStudentCodes && (
                      <div className="overflow-x-auto border border-slate-100 dark:border-slate-800 rounded-xl">
                        <table className="w-full text-xs">
                          <thead className="bg-slate-50 dark:bg-slate-800 text-left">
                            <tr>
                              <th className="p-2">Sr.</th>
                              <th className="p-2">Student</th>
                              <th className="p-2">Reg. ID</th>
                              <th className="p-2">Batch</th>
                              <th className="p-2">Unique Exam Code</th>
                              <th className="p-2">Status</th>
                              <th className="p-2 text-right">Actions</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                            {(codesData.codes || []).map((row: any) => (
                              <tr key={row.student_id}>
                                <td className="p-2">{row.sr_no}</td>
                                <td className="p-2 font-medium">{row.student_name}</td>
                                <td className="p-2 font-mono">{row.student_code}</td>
                                <td className="p-2">{row.batch_name}</td>
                                <td className="p-2 font-mono font-bold">
                                  <span className="inline-flex items-center gap-1.5">
                                    {row.access_code || '—'}
                                    {row.access_code && !row.access_code.startsWith('(') && (
                                      <button
                                        type="button"
                                        onClick={() => {
                                          navigator.clipboard?.writeText(row.access_code);
                                          showToast('Copied access code', 'info');
                                        }}
                                        title="Copy code"
                                      >
                                        <Copy className="w-3 h-3 text-slate-400 hover:text-indigo-600" />
                                      </button>
                                    )}
                                  </span>
                                </td>
                                <td className="p-2">{row.exam_status_label}</td>
                                <td className="p-2 text-right space-x-2">
                                  {!row.is_used && row.is_active && (
                                    <button type="button" onClick={() => revokeStudentCode(viewExam, row.student_id)} className="text-rose-600 font-semibold hover:underline">Revoke</button>
                                  )}
                                  {!row.is_used && (
                                    <button type="button" onClick={() => requestRegenerateStudentCode(viewExam, row.student_id, row.student_name)} className="text-indigo-600 font-semibold hover:underline">Regenerate</button>
                                  )}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </>
                ) : null}

                <p className="text-xs text-slate-500">
                  All student question papers are pre-generated and stored before exam start. Share the downloaded Excel file and Student Instructions PDF with students.
                </p>
              </div>
            )}

            {/* Section 7: Examination Reports */}
            {activeTab === 'reports' && (
              <div className="space-y-4">
                {statsData ? (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800"><div className="text-slate-500">Assigned / Attempted</div><div className="text-lg font-bold">{statsData.total_assigned} / {statsData.attempted_count}</div></div>
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800"><div className="text-slate-500">Absent</div><div className="text-lg font-bold">{statsData.absent_count}</div></div>
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800"><div className="text-slate-500">Pass Rate</div><div className="text-lg font-bold text-emerald-600">{statsData.pass_percentage}%</div></div>
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800"><div className="text-slate-500">Avg / High / Low</div><div className="text-lg font-bold">{statsData.average_percentage}%</div><div className="text-[11px] text-slate-400">H {statsData.highest_percentage}% • L {statsData.lowest_percentage}%</div></div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => navigate(`/admin/reports?examId=${viewExam.id}`)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 text-white px-4 py-2 text-xs font-semibold"
                      >
                        <FileBarChart2 className="w-3.5 h-3.5" /> Open Full Proctoring &amp; Score Reports
                      </button>
                      <button
                        type="button"
                        onClick={() => openMonitoring(viewExam)}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 px-4 py-2 text-xs font-semibold"
                      >
                        <ShieldCheck className="w-3.5 h-3.5" /> Open Live Proctoring Audit
                      </button>
                    </div>
                  </>
                ) : (
                  <p className="text-xs text-slate-400">Loading examination statistics...</p>
                )}
              </div>
            )}
          </>
        )}
      </Modal>

      {/* Monitoring Modal (Teacher Live Proctoring Dashboard) */}
      <Modal
        open={Boolean(monitoringData)}
        onClose={() => setMonitoringData(null)}
        size="4xl"
        zIndexClassName="z-[55]"
        title={monitoringData ? `Proctoring Dashboard & Audit — ${monitoringData.exam.title}` : ''}
        headerExtra={
          monitoringData ? (
            <button
              type="button"
              onClick={() => downloadAuditExport(monitoringData.exam)}
              className="rounded-lg bg-indigo-50 text-indigo-700 px-3 py-1.5 text-xs font-semibold hover:bg-indigo-100"
            >
              Export Audit JSON
            </button>
          ) : null
        }
        footer={
          <button
            type="button"
            onClick={() => setMonitoringData(null)}
            className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium"
          >
            Close
          </button>
        }
      >
        {monitoringData && (
          monitoringData.attempts.length === 0 ? (
            <p className="text-xs text-slate-400 py-6 text-center">No active or completed attempts recorded yet.</p>
          ) : (
            <div className="space-y-3">
              {monitoringData.attempts.map((att: any) => (
                <div key={att.attempt_id} className="rounded-xl border border-slate-200 dark:border-slate-700 p-3.5 text-xs space-y-2">
                  <div className="flex flex-wrap justify-between items-center gap-2">
                    <div>
                      <span className="font-bold">{att.student_name} ({att.student_code})</span>
                      <span className="ml-2 text-slate-400 capitalize">[{att.status.replace('_', ' ')}]</span>
                    </div>
                    <span className={`px-2 py-0.5 rounded-full font-semibold ${att.flagged ? 'bg-rose-100 text-rose-700' : 'bg-emerald-100 text-emerald-700'}`}>
                      Warnings: {att.warning_count} / {att.warning_threshold} {att.flagged ? '(FLAGGED)' : ''}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2 text-[11px]">
                    <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">Camera: <strong>{att.camera_status || 'pending'}</strong></span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">Face: <strong>{att.face_status || 'pending'}</strong></span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">Lighting: <strong>{att.lighting_status || 'pending'}</strong></span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">Fullscreen: <strong>{att.fullscreen_active === false ? 'Exited' : 'Active'}</strong></span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {att.events.map((ev: any, idx: number) => (
                      <span key={idx} className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[11px]">
                        {ev.event_type} ({new Date(ev.occurred_at).toLocaleTimeString()})
                      </span>
                    ))}
                    {att.events.length === 0 && <span className="text-slate-400">Clean session (no warnings).</span>}
                  </div>
                </div>
              ))}
            </div>
          )
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(pendingRegenerate)}
        title="Regenerate Student Access Code?"
        message={
          pendingRegenerate
            ? `Regenerating a new code for ${pendingRegenerate.studentName} will immediately revoke their previous access code.`
            : ''
        }
        confirmLabel="Revoke Old & Regenerate Code"
        onConfirm={confirmRegenerateStudentCode}
        onCancel={() => setPendingRegenerate(null)}
      />

      <ConfirmDialog
        open={Boolean(pendingArchive)}
        title="Archive Examination?"
        message={
          pendingArchive
            ? `"${pendingArchive.title}" will be moved to Archived Exams. All assigned students, papers, access codes, attempts, marks, and reports will be preserved.`
            : ''
        }
        confirmLabel="Move to Archived Exams"
        onConfirm={confirmArchiveExam}
        onCancel={() => setPendingArchive(null)}
      />

      <ConfirmDialog
        open={confirmFreshRegen}
        title="Fresh Regenerate All Questions?"
        message="This starts a new Question Bank version and regenerates all questions from scratch instead of preserving already validated items. Use 'Generate Missing Questions' to fill only missing items."
        confirmLabel="Yes, Fresh Regenerate All"
        onConfirm={() => {
          setConfirmFreshRegen(false);
          handleGenerationAction('fresh');
        }}
        onCancel={() => setConfirmFreshRegen(false)}
      />
    </div>
  );
};
