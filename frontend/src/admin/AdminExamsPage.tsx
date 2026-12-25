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
import { Camera, ChevronDown, ChevronUp, Trash2, VideoOff } from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadFileWithAuth } from '../services/api';
import { Batch, Exam, Student } from '../types';
import {
  BEGINNER_DEFAULT_TOPICS,
  CURRICULUM_MODULES,
  SUPPORTED_LANGUAGES,
} from '../utils/curriculum';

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
  coding_language: 'python',
  batch_id: '',
  batch_ids: [] as string[],
  student_ids: [] as string[],
  excluded_student_ids: [] as string[],
  proctoring_student_ids: null as string[] | null,
  assign_all: false,
  syllabus_topics_text: BEGINNER_DEFAULT_TOPICS.join(', '),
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
  proctor_browser_visibility: true,
  proctor_copy_paste_restrict: true,
  proctor_camera_disconnect_alert: true,
  proctor_auto_submit_timer: true,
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
  const [wizardStep, setWizardStep] = useState<1 | 2 | 3 | 4 | 5 | 6>(1);
  const [editing, setEditing] = useState<Exam | null>(null);
  const [form, setForm] = useState({ ...DEFAULT_FORM });
  const [studentSearch, setStudentSearch] = useState('');
  const [proctorSearch, setProctorSearch] = useState('');
  const [monitorFilter, setMonitorFilter] = useState<string>('all');
  const [editingBankQ, setEditingBankQ] = useState<any | null>(null);
  const [savingBankQ, setSavingBankQ] = useState(false);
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
  const [complianceReport, setComplianceReport] = useState<any>(null);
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
    setProctorSearch('');
    setWizardStep(1);
    setForm({
      ...DEFAULT_FORM,
      exam_date: new Date().toISOString().slice(0, 10),
      batch_ids: [],
      student_ids: [],
      excluded_student_ids: [],
      proctoring_student_ids: null,
      assign_all: false,
    });
    setShowModal(true);
  };

  const openEdit = (ex: Exam) => {
    setEditing(ex);
    const assignedIds = ex.assigned_student_ids || [];
    const exBatchIds = ex.batch_ids && ex.batch_ids.length > 0 ? ex.batch_ids : ex.batch_id ? [ex.batch_id] : [];
    setInitialAssignedIds(assignedIds);
    setStudentSearch('');
    setProctorSearch('');
    setWizardStep(1);
    setForm({
      ...DEFAULT_FORM,
      title: ex.title,
      description: ex.description || '',
      course_name: ex.course_name,
      coding_language: ex.coding_language || 'python',
      batch_id: ex.batch_id || '',
      batch_ids: exBatchIds,
      student_ids: assignedIds,
      excluded_student_ids: [],
      proctoring_student_ids: ex.proctoring_enabled_student_ids || assignedIds,
      assign_all: false,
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
      proctor_browser_visibility: ex.proctor_browser_visibility ?? true,
      proctor_copy_paste_restrict: ex.proctor_copy_paste_restrict ?? true,
      proctor_camera_disconnect_alert: ex.proctor_camera_disconnect_alert ?? true,
      proctor_auto_submit_timer: ex.proctor_auto_submit_timer ?? true,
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
      const activeStudentIdsAll = students.filter((s) => s.is_active).map((s) => s.id);
      const excludedSet = new Set(form.excluded_student_ids || []);
      const baseAssigned = form.assign_all ? activeStudentIdsAll : form.student_ids;
      const targetStudentIds = Array.from(new Set(baseAssigned)).filter((id) => !excludedSet.has(id));
      const fullSelectedBatchIds = form.batch_ids.filter((bid) => {
        const members = getActiveBatchStudentIds(bid);
        return members.length > 0 && members.every((sid) => targetStudentIds.includes(sid));
      });
      const resolvedProctoringIds =
        form.proctoring_student_ids !== null
          ? form.proctoring_student_ids.filter((id) => targetStudentIds.includes(id))
          : form.require_camera_proctoring
          ? targetStudentIds
          : [];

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
            excluded_student_ids: Array.from(excludedSet),
            proctoring_student_ids: resolvedProctoringIds,
          }),
        });
        showToast('Examination schedule updated.', 'success');
      } else {
        const payload = {
          title: form.title,
          description: form.description || null,
          course_name: form.course_name,
          coding_language: form.coding_language || 'python',
          batch_id: fullSelectedBatchIds.length === 1 ? fullSelectedBatchIds[0] : null,
          batch_ids: fullSelectedBatchIds,
          student_ids: targetStudentIds,
          excluded_student_ids: Array.from(excludedSet),
          proctoring_student_ids: resolvedProctoringIds,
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
          proctor_browser_visibility: form.proctor_browser_visibility,
          proctor_copy_paste_restrict: form.proctor_copy_paste_restrict,
          proctor_camera_disconnect_alert: form.proctor_camera_disconnect_alert,
          proctor_auto_submit_timer: form.proctor_auto_submit_timer,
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
          const [rows, comp] = await Promise.all([
            apiRequest<any[]>(`/admin/exams/${exam.id}/question-bank`),
            apiRequest<any>(`/admin/exams/${exam.id}/compliance-report`).catch(() => null),
          ]);
          setQuestionBank(Array.isArray(rows) ? rows : []);
          if (comp) setComplianceReport(comp);
        } else if (tab === 'papers') {
          const rows = await apiRequest<any[]>(`/admin/exams/${exam.id}/papers`);
          setStudentPapers(Array.isArray(rows) ? rows : []);
        } else if (tab === 'progress') {
          const [st, logs] = await Promise.all([
            apiRequest<any>(`/admin/exams/${exam.id}/generation-status`),
            apiRequest<any[]>(`/admin/exams/${exam.id}/generation-logs`).catch(() => []),
          ]);
          setGenStatus(st);
          if (st?.compliance_report) setComplianceReport(st.compliance_report);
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
    setComplianceReport(null);
    setStudentPapers([]);
    setAssignmentsData(null);
    setStatsData(null);
    await Promise.all([
      fetchExamCodes(exam),
      apiRequest<any>(`/admin/exams/${exam.id}/generation-status`)
        .then((st) => {
          setGenStatus(st);
          if (st?.compliance_report) setComplianceReport(st.compliance_report);
        })
        .catch(() => null),
      apiRequest<any>(`/admin/exams/${exam.id}/compliance-report`)
        .then((comp) => setComplianceReport(comp))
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

  const handleSaveEditedBankQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!viewExam || !editingBankQ) return;
    setSavingBankQ(true);
    try {
      await apiRequest(`/admin/exams/${viewExam.id}/questions/${editingBankQ.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          question_text: editingBankQ.question_text,
          topic: editingBankQ.topic,
          difficulty: editingBankQ.difficulty,
          code_snippet: editingBankQ.code_snippet || null,
          marks: Number(editingBankQ.marks || 1),
          options: editingBankQ.options,
          correct_answer: editingBankQ.correct_answer,
          explanation: editingBankQ.explanation,
          starter_code: editingBankQ.starter_code,
          reference_solution: editingBankQ.reference_solution,
          input_description: editingBankQ.input_description,
          output_description: editingBankQ.output_description,
          constraints: editingBankQ.constraints,
        }),
      });
      showToast('Exam question updated & curriculum-validated.', 'success');
      setEditingBankQ(null);
      await fetchWorkspaceSection(viewExam, 'bank');
    } catch (err: any) {
      showToast(err.message || 'Failed to update exam question', 'error');
    } finally {
      setSavingBankQ(false);
    }
  };

  const handleDeleteBankQuestion = async (questionId: string) => {
    if (!viewExam) return;
    try {
      await apiRequest(`/admin/exams/${viewExam.id}/questions/${questionId}`, { method: 'DELETE' });
      showToast('Question deleted from exam bank.', 'success');
      await fetchWorkspaceSection(viewExam, 'bank');
    } catch (err: any) {
      showToast(err.message || 'Failed to delete question', 'error');
    }
  };

  const handleMoveBankQuestion = async (idx: number, dir: -1 | 1) => {
    if (!viewExam) return;
    const targetIdx = idx + dir;
    if (targetIdx < 0 || targetIdx >= questionBank.length) return;
    const nextOrder = [...questionBank];
    const [item] = nextOrder.splice(idx, 1);
    nextOrder.splice(targetIdx, 0, item);
    setQuestionBank(nextOrder);
    try {
      await apiRequest(`/admin/exams/${viewExam.id}/question-bank/reorder`, {
        method: 'POST',
        body: JSON.stringify({ question_ids: nextOrder.map((q) => q.id) }),
      });
    } catch (err: any) {
      showToast(err.message || 'Failed to reorder questions', 'error');
      await fetchWorkspaceSection(viewExam, 'bank');
    }
  };

  const handleToggleStudentCamera = async (studentId: string, enabled: boolean) => {
    if (!viewExam) return;
    try {
      const updated = await apiRequest<any>(`/admin/exams/${viewExam.id}/proctoring-students`, {
        method: 'PUT',
        body: JSON.stringify({ student_settings: { [studentId]: enabled } }),
      });
      setAssignmentsData({ exam: viewExam, ...updated });
      showToast(`Camera proctoring ${enabled ? 'enabled' : 'disabled'} for student.`, 'success');
    } catch (err: any) {
      showToast(err.message || 'Failed to update student proctoring', 'error');
    }
  };

  const handleBulkStudentCamera = async (enabled: boolean) => {
    if (!viewExam) return;
    try {
      const updated = await apiRequest<any>(`/admin/exams/${viewExam.id}/proctoring-students`, {
        method: 'PUT',
        body: JSON.stringify({ select_all: enabled }),
      });
      setAssignmentsData({ exam: viewExam, ...updated });
      showToast(`Camera proctoring ${enabled ? 'enabled' : 'disabled'} for all assigned students.`, 'success');
    } catch (err: any) {
      showToast(err.message || 'Failed to update bulk proctoring', 'error');
    }
  };

  const handleReviewMonitoringEvent = async (
    eventId: string,
    reviewStatus: 'confirmed' | 'dismissed',
  ) => {
    if (!monitoringData?.exam) return;
    try {
      await apiRequest(`/admin/exams/${monitoringData.exam.id}/monitoring/events/${eventId}/review`, {
        method: 'POST',
        body: JSON.stringify({ review_status: reviewStatus }),
      });
      showToast(`Alert marked ${reviewStatus}.`, 'success');
      await openMonitoring(monitoringData.exam);
    } catch (err: any) {
      showToast(err.message || 'Failed to review monitoring event', 'error');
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
                      {ex.duration_minutes} mins • Hard Close: {ex.end_time.slice(0, 5)} IST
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
        subtitle={`Step ${wizardStep} of 6: Guided Exam Configuration -> Pre-generate Questions -> Preview -> Assign & Proctoring -> Publish`}
        subheader={
          <div className="flex flex-wrap gap-1.5 text-[11px]">
            {(
              [
                { step: 1, label: '1. Basic Details' },
                { step: 2, label: '2. Curriculum' },
                { step: 3, label: '3. Distribution' },
                { step: 4, label: '4. Students & Camera' },
                { step: 5, label: '5. Security' },
                { step: 6, label: '6. Confirm' },
              ] as const
            ).map((s) => (
              <button
                key={s.step}
                type="button"
                onClick={() => setWizardStep(s.step)}
                className={`px-2.5 py-1 rounded-lg font-semibold transition ${
                  wizardStep === s.step
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : wizardStep > s.step
                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        }
        footer={
          <>
            <button
              type="button"
              disabled={submittingExam}
              onClick={() => setShowModal(false)}
              className="rounded-xl border border-slate-200 dark:border-slate-700 px-3.5 py-2 text-xs font-semibold"
            >
              Cancel
            </button>
            {wizardStep > 1 && (
              <button
                type="button"
                onClick={() => setWizardStep((s) => Math.max(1, s - 1) as any)}
                className="rounded-xl border border-slate-300 dark:border-slate-700 px-3.5 py-2 text-xs font-semibold"
              >
                Previous
              </button>
            )}
            {wizardStep < 6 && (
              <button
                type="button"
                onClick={() => setWizardStep((s) => Math.min(6, s + 1) as any)}
                className="rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 text-xs font-semibold"
              >
                Next Step
              </button>
            )}
            <button
              type="submit"
              disabled={submittingExam || !scheduleValidation.valid}
              className="rounded-xl bg-slate-800 hover:bg-slate-700 text-white px-4 py-2 text-xs font-semibold disabled:opacity-40"
            >
              {editing ? 'Save Changes' : 'Save as Draft'}
            </button>
            {!editing && (
              <button
                type="button"
                disabled={submittingExam || !scheduleValidation.valid}
                onClick={(e) => saveExam(e, true)}
                className="rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 text-xs font-semibold disabled:opacity-40"
              >
                Save &amp; Generate Papers
              </button>
            )}
          </>
        }
      >
              {(() => {
                const activeStudentsAll = students.filter((st) => st.is_active);
                const checkedTopics = form.syllabus_topics_text
                  .split(',')
                  .map((t) => t.trim())
                  .filter(Boolean);
                const toggleCurriculumTopic = (topicName: string, checked: boolean) => {
                  const next = checked
                    ? Array.from(new Set([...checkedTopics, topicName]))
                    : checkedTopics.filter((t) => t.toLowerCase() !== topicName.toLowerCase());
                  setForm((f) => ({ ...f, syllabus_topics_text: next.join(', ') }));
                };
                const excludedSet = new Set(form.excluded_student_ids || []);
                const assignedEffectiveList = (
                  form.assign_all
                    ? activeStudentsAll
                    : activeStudentsAll.filter((s) => form.student_ids.includes(s.id))
                ).filter((s) => !excludedSet.has(s.id));
                const assignedEffectiveIds = assignedEffectiveList.map((s) => s.id);
                const proctoringSet = new Set(
                  form.proctoring_student_ids !== null
                    ? form.proctoring_student_ids
                    : form.require_camera_proctoring
                    ? assignedEffectiveIds
                    : [],
                );

                return (
                  <div className="space-y-4">
                    {/* STEP 1: Basic Exam Details & IST Schedule */}
                    {wizardStep === 1 && (
                      <div className="space-y-4">
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                          <div className="sm:col-span-2">
                            <label className="text-xs font-semibold">Exam Name *</label>
                            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Python Mid-Term Assessment" className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
                          </div>
                          <div>
                            <label className="text-xs font-semibold">Programming Language *</label>
                            <select
                              value={form.coding_language}
                              onChange={(e) => setForm({ ...form, coding_language: e.target.value })}
                              className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
                            >
                              {SUPPORTED_LANGUAGES.map((lang) => (
                                <option key={lang.id} value={lang.id}>
                                  {lang.label}
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          <div>
                            <label className="text-xs font-semibold">Subject / Course *</label>
                            <input required value={form.course_name} onChange={(e) => setForm({ ...form, course_name: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
                          </div>
                          <div>
                            <label className="text-xs font-semibold">Passing % (Pass Marks: {((form.total_marks * form.passing_percentage) / 100).toFixed(1)})</label>
                            <input type="number" min={0} max={100} value={form.passing_percentage} onChange={(e) => setForm({ ...form, passing_percentage: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
                          </div>
                        </div>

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
                                <strong className="font-mono">{scheduleValidation.latestStart} IST</strong>
                              </span>
                            ) : (
                              <span>{scheduleValidation.message}</span>
                            )}
                          </div>
                        </div>

                        <div>
                          <label className="text-xs font-semibold">Exam Instructions</label>
                          <textarea rows={2} value={form.instructions} onChange={(e) => setForm({ ...form, instructions: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
                        </div>
                      </div>
                    )}

                    {/* STEP 2: Curriculum Topic Checklist & Reference Study Material */}
                    {wizardStep === 2 && (
                      <div className="space-y-3">
                        <div className="rounded-xl bg-slate-50 dark:bg-slate-800/50 p-3.5 space-y-3 border border-slate-200 dark:border-slate-700">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <h3 className="text-xs font-bold uppercase text-slate-700 dark:text-slate-200">
                                Student Learning Level — Select Taught Topics ({checkedTopics.length} selected)
                              </h3>
                              <p className="text-[11px] text-slate-500">
                                AI question generation &amp; AST validation will strictly forbid untaught syntax (e.g. .split(), map(), lists, def) unless checked here.
                              </p>
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              <button
                                type="button"
                                onClick={() => setForm((f) => ({ ...f, syllabus_topics_text: BEGINNER_DEFAULT_TOPICS.join(', ') }))}
                                className="rounded-lg bg-orange-50 text-orange-700 px-2.5 py-1 text-[11px] font-semibold hover:bg-orange-100"
                              >
                                Beginner Preset
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  setForm((f) => ({
                                    ...f,
                                    syllabus_topics_text: CURRICULUM_MODULES.flatMap((m) => m.topics).join(', '),
                                  }))
                                }
                                className="rounded-lg border border-slate-300 dark:border-slate-600 px-2.5 py-1 text-[11px] font-semibold"
                              >
                                Select All
                              </button>
                              <label className="cursor-pointer inline-flex items-center gap-1 rounded-lg bg-indigo-50 text-indigo-700 px-2.5 py-1 text-[11px] font-semibold hover:bg-indigo-100">
                                <FileUp className="w-3.5 h-3.5" />
                                {uploadingDoc ? 'Parsing...' : 'Upload PDF/DOCX'}
                                <input type="file" accept=".pdf,.docx,.txt,.md" className="hidden" onChange={handleSyllabusDocUpload} />
                              </label>
                            </div>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-56 overflow-y-auto pr-1">
                            {CURRICULUM_MODULES.map((mod) => {
                              const allChecked = mod.topics.every((t) =>
                                checkedTopics.some((ct) => ct.toLowerCase() === t.toLowerCase()),
                              );
                              return (
                                <div key={mod.group} className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-2.5 space-y-1.5">
                                  <div className="flex items-center justify-between">
                                    <span className="text-[11px] font-bold">{mod.group}</span>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        const next = allChecked
                                          ? checkedTopics.filter((ct) => !mod.topics.some((t) => t.toLowerCase() === ct.toLowerCase()))
                                          : Array.from(new Set([...checkedTopics, ...mod.topics]));
                                        setForm((f) => ({ ...f, syllabus_topics_text: next.join(', ') }));
                                      }}
                                      className="text-[10px] font-semibold text-indigo-600 hover:underline"
                                    >
                                      {allChecked ? 'Uncheck' : 'Check Group'}
                                    </button>
                                  </div>
                                  <div className="flex flex-wrap gap-1.5">
                                    {mod.topics.map((topicName) => {
                                      const checked = checkedTopics.some((ct) => ct.toLowerCase() === topicName.toLowerCase());
                                      return (
                                        <label
                                          key={topicName}
                                          className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[11px] cursor-pointer ${
                                            checked
                                              ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-200 font-semibold'
                                              : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'
                                          }`}
                                        >
                                          <input
                                            type="checkbox"
                                            checked={checked}
                                            onChange={(e) => toggleCurriculumTopic(topicName, e.target.checked)}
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

                          <div>
                            <label className="text-[11px] font-semibold text-slate-500 block mb-1">
                              Active Topics List (editable comma-separated)
                            </label>
                            <input
                              value={form.syllabus_topics_text}
                              onChange={(e) => setForm({ ...form, syllabus_topics_text: e.target.value })}
                              placeholder="Comma-separated topics"
                              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs"
                            />
                          </div>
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
                            placeholder="Reference Study Material / Definitions / Examples..."
                            className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs"
                          />
                        </div>
                      </div>
                    )}

                    {/* STEP 3: Question Distribution & AI Settings */}
                    {wizardStep === 3 && (
                      <div className="space-y-3">
                        <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-3.5 space-y-3">
                          <div className="flex justify-between items-center text-xs">
                            <span className="font-bold uppercase text-slate-600 dark:text-slate-300">
                              Question Type Distribution (MCQ, Output Prediction, Coding)
                            </span>
                            <span className="font-bold text-indigo-600">
                              Total Questions: {totalQuestionCount} • Total Marks: {form.total_marks}
                            </span>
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
                              <span className="font-semibold">Difficulty Breakdown (Easy + Medium + Hard = {difficultySum})</span>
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
                                  First-Time Learner (70/30)
                                </button>
                              </div>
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
                          <div>
                            <label className="font-semibold">Preferred AI Provider</label>
                            <select value={form.selected_ai_provider} onChange={(e) => setForm({ ...form, selected_ai_provider: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2">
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
                            <label className="font-semibold">Bank Reserve Ratio ({form.paper_reserve_ratio}x)</label>
                            <input type="number" min={1} max={3} step={0.1} value={form.paper_reserve_ratio} onChange={(e) => setForm({ ...form, paper_reserve_ratio: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2" />
                          </div>
                          <div>
                            <label className="font-semibold">Max Exam Token Budget</label>
                            <input type="number" min={5000} placeholder="Default 200,000" value={form.max_tokens_budget} onChange={(e) => setForm({ ...form, max_tokens_budget: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2" />
                          </div>
                        </div>
                      </div>
                    )}

                    {/* STEP 4: Student Assignment & Per-Student Camera Proctoring */}
                    {wizardStep === 4 && (
                      <div className="space-y-3">
                        <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-3.5 space-y-3 bg-slate-50/60 dark:bg-slate-800/40">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <h3 className="text-xs font-bold uppercase text-slate-700 dark:text-slate-200">
                                Assign Students &amp; Batches
                              </h3>
                              <p className="text-[11px] text-slate-500">
                                Assign all active students, entire batches, or individual students, and optionally exclude any student.
                              </p>
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              <button
                                type="button"
                                onClick={() => setForm((f) => ({ ...f, assign_all: !f.assign_all, excluded_student_ids: [] }))}
                                className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold ${
                                  form.assign_all
                                    ? 'bg-emerald-600 text-white'
                                    : 'bg-white border border-slate-200 text-slate-700'
                                }`}
                              >
                                {form.assign_all ? 'All Active Selected ✓' : `Select All Active (${activeStudentsAll.length})`}
                              </button>
                              <button
                                type="button"
                                disabled={form.batch_ids.length === 0}
                                onClick={selectAllInSelectedBatches}
                                className="rounded-lg bg-indigo-50 text-indigo-700 hover:bg-indigo-100 disabled:opacity-40 px-2.5 py-1 text-[11px] font-semibold"
                              >
                                Select Batches
                              </button>
                              <button
                                type="button"
                                onClick={() => setForm((f) => ({ ...f, assign_all: false, batch_ids: [], student_ids: [], excluded_student_ids: [] }))}
                                className="rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-[11px] font-semibold text-slate-600"
                              >
                                Clear
                              </button>
                            </div>
                          </div>

                          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-[11px]">
                            <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 p-2">
                              <div className="text-slate-500">Active Total</div>
                              <div className="text-sm font-bold">{activeStudentsAll.length}</div>
                            </div>
                            <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 p-2">
                              <div className="text-slate-500">Assigned</div>
                              <div className="text-sm font-bold text-indigo-600">{assignedEffectiveIds.length}</div>
                            </div>
                            <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 p-2">
                              <div className="text-slate-500">Excluded</div>
                              <div className="text-sm font-bold text-rose-600">{excludedSet.size}</div>
                            </div>
                            <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 p-2">
                              <div className="text-slate-500">Camera ON</div>
                              <div className="text-sm font-bold text-emerald-600">
                                {form.require_camera_proctoring ? proctoringSet.size : 0}
                              </div>
                            </div>
                            <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 p-2">
                              <div className="text-slate-500">Camera OFF</div>
                              <div className="text-sm font-bold text-amber-600">
                                {form.require_camera_proctoring
                                  ? Math.max(0, assignedEffectiveIds.length - proctoringSet.size)
                                  : assignedEffectiveIds.length}
                              </div>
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
                                    className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs cursor-pointer ${
                                      checked
                                        ? 'border-indigo-500 bg-indigo-50 text-indigo-700'
                                        : 'border-slate-200 bg-white text-slate-700'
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
                            </div>
                          </div>

                          {!form.assign_all && (
                            <div className="space-y-1.5">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <label className="text-[11px] font-semibold text-slate-600">
                                  Individual Assignment ({form.student_ids.length} selected)
                                </label>
                                <input
                                  type="text"
                                  value={studentSearch}
                                  onChange={(e) => setStudentSearch(e.target.value)}
                                  placeholder="Search students..."
                                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs w-52"
                                />
                              </div>
                              <div className="rounded-xl border border-slate-200 bg-white p-2 max-h-32 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-1 text-xs">
                                {activeStudentsAll
                                  .filter((st) => {
                                    const q = studentSearch.trim().toLowerCase();
                                    return !q || st.full_name.toLowerCase().includes(q) || st.student_code.toLowerCase().includes(q);
                                  })
                                  .map((st) => (
                                    <label key={st.id} className="flex items-center gap-2 cursor-pointer px-1.5 py-1 rounded hover:bg-slate-50">
                                      <input
                                        type="checkbox"
                                        checked={form.student_ids.includes(st.id) && !excludedSet.has(st.id)}
                                        onChange={(e) => {
                                          setForm((f) => ({
                                            ...f,
                                            excluded_student_ids: e.target.checked
                                              ? f.excluded_student_ids.filter((id) => id !== st.id)
                                              : f.excluded_student_ids,
                                            student_ids: e.target.checked
                                              ? Array.from(new Set([...f.student_ids, st.id]))
                                              : f.student_ids.filter((id) => id !== st.id),
                                          }));
                                        }}
                                      />
                                      <span className="truncate">{st.full_name} ({st.student_code})</span>
                                    </label>
                                  ))}
                              </div>
                            </div>
                          )}

                          {/* Per-Student Camera Proctoring Control */}
                          {assignedEffectiveList.length > 0 && (
                            <div className="rounded-xl border border-indigo-200 bg-white dark:bg-slate-900 p-3 space-y-2">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div>
                                  <h4 className="text-xs font-bold text-slate-800 dark:text-white flex items-center gap-1.5">
                                    <Camera className="w-3.5 h-3.5 text-indigo-600" />
                                    Individual Student Camera Proctoring Settings
                                  </h4>
                                  <p className="text-[11px] text-slate-500">
                                    Only students checked below will receive camera permission requests or face monitoring.
                                  </p>
                                </div>
                                <div className="flex flex-wrap gap-1.5 text-[11px]">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setForm((f) => ({ ...f, require_camera_proctoring: true, proctoring_student_ids: assignedEffectiveIds }))
                                    }
                                    className="rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-0.5 font-semibold"
                                  >
                                    Select All
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => setForm((f) => ({ ...f, proctoring_student_ids: [] }))}
                                    className="rounded-lg bg-amber-50 text-amber-800 border border-amber-200 px-2 py-0.5 font-semibold"
                                  >
                                    Select None
                                  </button>
                                  <input
                                    type="text"
                                    value={proctorSearch}
                                    onChange={(e) => setProctorSearch(e.target.value)}
                                    placeholder="Filter assigned..."
                                    className="rounded-lg border border-slate-200 px-2 py-0.5 text-[11px] w-36"
                                  />
                                </div>
                              </div>

                              <div className="max-h-36 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800 text-xs">
                                {assignedEffectiveList
                                  .filter((st) => {
                                    const q = proctorSearch.trim().toLowerCase();
                                    return !q || st.full_name.toLowerCase().includes(q) || st.student_code.toLowerCase().includes(q);
                                  })
                                  .map((st) => {
                                    const camOn = form.require_camera_proctoring && proctoringSet.has(st.id);
                                    return (
                                      <div key={st.id} className="py-1.5 flex items-center justify-between gap-2">
                                        <span className="truncate font-medium">
                                          {st.full_name} <span className="font-mono text-slate-400">({st.student_code})</span>
                                        </span>
                                        <div className="flex items-center gap-2 shrink-0">
                                          <button
                                            type="button"
                                            onClick={() => {
                                              const currentBase =
                                                form.proctoring_student_ids !== null
                                                  ? form.proctoring_student_ids
                                                  : form.require_camera_proctoring
                                                  ? assignedEffectiveIds
                                                  : [];
                                              const nextIds = camOn
                                                ? currentBase.filter((id) => id !== st.id)
                                                : Array.from(new Set([...currentBase, st.id]));
                                              setForm((f) => ({
                                                ...f,
                                                require_camera_proctoring: nextIds.length > 0 ? true : f.require_camera_proctoring,
                                                proctoring_student_ids: nextIds,
                                              }));
                                            }}
                                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                                              camOn
                                                ? 'bg-emerald-100 text-emerald-700'
                                                : 'bg-slate-200 text-slate-600'
                                            }`}
                                          >
                                            {camOn ? <Camera className="w-3 h-3" /> : <VideoOff className="w-3 h-3" />}
                                            {camOn ? 'Camera ON' : 'Camera OFF'}
                                          </button>
                                          <button
                                            type="button"
                                            onClick={() =>
                                              setForm((f) => ({
                                                ...f,
                                                excluded_student_ids: Array.from(new Set([...f.excluded_student_ids, st.id])),
                                                student_ids: f.student_ids.filter((id) => id !== st.id),
                                              }))
                                            }
                                            className="text-[11px] text-rose-600 hover:underline"
                                          >
                                            Exclude
                                          </button>
                                        </div>
                                      </div>
                                    );
                                  })}
                              </div>
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    {/* STEP 5: Configurable Exam Security & Integrity Settings */}
                    {wizardStep === 5 && (
                      <div className="space-y-4">
                        <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 space-y-3">
                          <div className="text-xs font-bold uppercase text-slate-600 dark:text-slate-300">
                            Exam Delivery &amp; Proctoring Controls
                          </div>
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.require_camera_proctoring} onChange={(e) => setForm({ ...form, require_camera_proctoring: e.target.checked })} /> Master Camera AI Proctoring</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.require_fullscreen} onChange={(e) => setForm({ ...form, require_fullscreen: e.target.checked })} /> Fullscreen Enforcement</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.monitor_tab_switch} onChange={(e) => setForm({ ...form, monitor_tab_switch: e.target.checked })} /> Tab Switch Detection</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.proctor_browser_visibility} onChange={(e) => setForm({ ...form, proctor_browser_visibility: e.target.checked })} /> Browser Visibility Detection</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.proctor_copy_paste_restrict} onChange={(e) => setForm({ ...form, proctor_copy_paste_restrict: e.target.checked })} /> Copy/Paste Restriction</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.detect_multiple_faces} onChange={(e) => setForm({ ...form, detect_multiple_faces: e.target.checked })} /> Multiple-Face Detection</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.detect_no_face} onChange={(e) => setForm({ ...form, detect_no_face: e.target.checked })} /> Face Presence / No-Face Alert</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.proctor_camera_disconnect_alert} onChange={(e) => setForm({ ...form, proctor_camera_disconnect_alert: e.target.checked })} /> Camera Disconnection Alert</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.proctor_auto_submit_timer} onChange={(e) => setForm({ ...form, proctor_auto_submit_timer: e.target.checked })} /> Auto-Submit on Timer Expiry</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.randomize_questions} onChange={(e) => setForm({ ...form, randomize_questions: e.target.checked })} /> Randomize Questions</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.randomize_options} onChange={(e) => setForm({ ...form, randomize_options: e.target.checked })} /> Randomize Options</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.allow_navigation} onChange={(e) => setForm({ ...form, allow_navigation: e.target.checked })} /> Free Navigation</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.results_released} onChange={(e) => setForm({ ...form, results_released: e.target.checked })} /> Auto-Release Results</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.require_microphone} onChange={(e) => setForm({ ...form, require_microphone: e.target.checked })} /> Require Microphone</label>
                            <label className="flex items-center gap-2"><input type="checkbox" checked={form.capture_evidence} onChange={(e) => setForm({ ...form, capture_evidence: e.target.checked })} /> Capture Evidence</label>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 border-t border-slate-100 dark:border-slate-800 text-xs">
                            <label>Warning Threshold
                              <input type="number" min={1} max={50} value={form.warning_threshold} onChange={(e) => setForm({ ...form, warning_threshold: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2" />
                            </label>
                            <label>Max Tab Switches (1st = Final Warning)
                              <input type="number" min={1} max={10} value={form.max_tab_switches} onChange={(e) => setForm({ ...form, max_tab_switches: Math.max(1, Number(e.target.value) || 2) })} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2" />
                            </label>
                            <label>Evidence Retention (Days)
                              <input type="number" min={1} max={365} value={form.evidence_retention_days} onChange={(e) => setForm({ ...form, evidence_retention_days: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2" />
                            </label>
                          </div>
                        </div>
                      </div>
                    )}

                    {/* STEP 6: Confirm Summary */}
                    {wizardStep === 6 && (
                      <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/40 p-4 space-y-3 text-xs">
                        <h3 className="text-sm font-bold text-slate-900 dark:text-white">Review Examination Summary</h3>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          <div><strong>Title:</strong> {form.title || '(Untitled Exam)'}</div>
                          <div><strong>Language:</strong> <span className="uppercase font-semibold">{form.coding_language}</span></div>
                          <div><strong>IST Schedule:</strong> {form.exam_date} ({form.start_time}–{form.end_time}) • {form.duration_minutes} mins</div>
                          <div><strong>Marks:</strong> {form.total_marks} Total • {form.passing_percentage}% Pass</div>
                          <div className="sm:col-span-2">
                            <strong>Taught Topics ({checkedTopics.length}):</strong> {checkedTopics.join(', ') || 'None selected'}
                          </div>
                          <div>
                            <strong>Questions:</strong> MCQ {form.mcq_count} • Output {form.output_count} • Coding {form.coding_count}
                          </div>
                          <div>
                            <strong>Students:</strong> {assignedEffectiveIds.length} assigned ({form.require_camera_proctoring ? proctoringSet.size : 0} camera ON, {form.require_camera_proctoring ? Math.max(0, assignedEffectiveIds.length - proctoringSet.size) : assignedEffectiveIds.length} camera OFF)
                          </div>
                        </div>
                        <p className="text-[11px] text-slate-500 pt-1">
                          Click <strong>Save as Draft</strong> to save now, or <strong>Save &amp; Generate Papers</strong> to immediately run AI Question Bank pre-generation and preview questions before publishing.
                        </p>
                      </div>
                    )}
                  </div>
                );
              })()}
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
            ? `${viewExam.course_name} • ${viewExam.exam_date} (${viewExam.start_time.slice(0, 5)}–${viewExam.end_time.slice(0, 5)} IST) • Hard Close: ${viewExam.end_time.slice(0, 5)} IST`
            : undefined
        }
        headerExtra={
          viewExam && viewExam.status === 'draft' ? (
            <button
              type="button"
              disabled={(!genStatus?.papers_ready && !viewExam.papers_ready) || Boolean(complianceReport?.publish_blocked)}
              title={complianceReport?.publish_block_reason || 'Publish exam after papers pass syllabus compliance'}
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
                  <div><strong>Hard Window Close:</strong> {viewExam.end_time.slice(0, 5)} IST (auto-ends even for late logins; full duration requires starting by {viewExam.latest_start_time?.slice(0, 5) || formatMinutesHHMM(parseTimeMinutes(viewExam.end_time.slice(0, 5)) - viewExam.duration_minutes)} IST)</div>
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

            {/* Section 2: Assigned Students & Per-Student Camera Proctoring */}
            {activeTab === 'students' && (
              <div className="space-y-3">
                {!assignmentsData ? (
                  <p className="text-xs text-slate-400">Loading assigned students...</p>
                ) : (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs bg-slate-50 dark:bg-slate-800/60 p-3 rounded-xl border border-slate-200 dark:border-slate-700">
                      <div className="flex flex-wrap gap-3">
                        <span><strong>Assigned:</strong> {assignmentsData.summary?.assigned_count ?? assignmentsData.total_assigned ?? 0}</span>
                        <span className="text-emerald-700"><strong>Camera ON:</strong> {assignmentsData.summary?.camera_enabled_count ?? 0}</span>
                        <span className="text-amber-700"><strong>Camera OFF:</strong> {assignmentsData.summary?.camera_disabled_count ?? 0}</span>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handleBulkStudentCamera(true)}
                          className="rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200 px-2.5 py-1 font-semibold hover:bg-emerald-100"
                        >
                          Enable All Cameras
                        </button>
                        <button
                          type="button"
                          onClick={() => handleBulkStudentCamera(false)}
                          className="rounded-lg bg-amber-50 text-amber-800 border border-amber-200 px-2.5 py-1 font-semibold hover:bg-amber-100"
                        >
                          Disable All Cameras
                        </button>
                      </div>
                    </div>
                    <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
                      <table className="w-full text-xs">
                        <thead className="bg-slate-50 dark:bg-slate-800 text-left">
                          <tr>
                            <th className="p-2.5">Student</th>
                            <th className="p-2.5">Camera Proctoring</th>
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
                                <button
                                  type="button"
                                  onClick={() => handleToggleStudentCamera(row.student_id, !row.camera_proctoring_enabled)}
                                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-bold ${
                                    row.camera_proctoring_enabled
                                      ? 'bg-emerald-100 text-emerald-700'
                                      : 'bg-slate-200 text-slate-600'
                                  }`}
                                >
                                  {row.camera_proctoring_enabled ? <Camera className="w-3 h-3" /> : <VideoOff className="w-3 h-3" />}
                                  {row.camera_proctoring_enabled ? 'Proctored' : 'Camera OFF'}
                                </button>
                              </td>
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
                  </>
                )}
              </div>
            )}

            {/* Section 3: Question Bank Preview, Compliance Report, Edit, Reorder & Regenerate */}
            {activeTab === 'bank' && (
              <div className="space-y-3">
                {complianceReport && (
                  <div className={`rounded-xl border p-4 text-xs space-y-2 ${
                    complianceReport.publish_blocked
                      ? 'border-rose-200 bg-rose-50/70 dark:bg-rose-950/30 dark:border-rose-900'
                      : 'border-emerald-200 bg-emerald-50/70 dark:bg-emerald-950/30 dark:border-emerald-900'
                  }`}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-slate-900 dark:text-white">
                        Syllabus Compliance Report
                      </span>
                      <span className={`px-2.5 py-0.5 rounded-full font-bold uppercase ${
                        complianceReport.publish_blocked ? 'bg-rose-100 text-rose-800' : 'bg-emerald-100 text-emerald-800'
                      }`}>
                        {complianceReport.publish_blocked ? 'Publish Blocked' : 'Ready to Publish'}
                      </span>
                    </div>
                    <div className="text-slate-700 dark:text-slate-300">
                      <strong>Selected Syllabus Topics:</strong>{' '}
                      {(complianceReport.selected_syllabus_topics || []).join(', ') || 'None'}
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
                      <div className="rounded-lg bg-white/80 dark:bg-slate-900/60 p-2 border border-slate-200 dark:border-slate-700">
                        <div className="text-[11px] text-slate-500">Generated Questions</div>
                        <div className="text-sm font-bold text-slate-900 dark:text-white">{complianceReport.total_generated}</div>
                      </div>
                      <div className="rounded-lg bg-white/80 dark:bg-slate-900/60 p-2 border border-emerald-200">
                        <div className="text-[11px] text-emerald-700">Curriculum Validated</div>
                        <div className="text-sm font-bold text-emerald-700">{complianceReport.curriculum_validated}</div>
                      </div>
                      <div className="rounded-lg bg-white/80 dark:bg-slate-900/60 p-2 border border-rose-200">
                        <div className="text-[11px] text-rose-700">Rejected</div>
                        <div className="text-sm font-bold text-rose-700">{complianceReport.rejected}</div>
                      </div>
                      <div className="rounded-lg bg-white/80 dark:bg-slate-900/60 p-2 border border-amber-200">
                        <div className="text-[11px] text-amber-700">Needs Review</div>
                        <div className="text-sm font-bold text-amber-700">{complianceReport.needs_review}</div>
                      </div>
                    </div>
                    {complianceReport.publish_block_reason && (
                      <div className="text-rose-700 dark:text-rose-300 font-semibold">
                        {complianceReport.publish_block_reason}
                      </div>
                    )}
                  </div>
                )}
                <div className="flex justify-between items-center text-xs">
                  <span className="font-bold text-slate-700 dark:text-slate-200">
                    Question Bank ({questionBank.length} question(s))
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
                    {questionBank.map((q: any, idx: number) => {
                      const isCompliant = q.validation_status === 'valid' && q.validation_summary?.curriculum_compatible !== false;
                      const isRejected = q.validation_status === 'rejected' || q.validation_summary?.status === 'rejected';
                      return (
                      <div key={q.id} className={`rounded-xl border p-4 text-xs space-y-2 ${
                        isRejected
                          ? 'border-rose-300 bg-rose-50/40 dark:border-rose-800 dark:bg-rose-950/20'
                          : 'border-slate-200 dark:border-slate-700'
                      }`}>
                        <div className="flex flex-wrap justify-between items-center gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-bold">Q{idx + 1}</span>
                            <span className="px-2 py-0.5 rounded bg-indigo-100 text-indigo-700 font-semibold uppercase">{q.question_type}</span>
                            <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 capitalize">{q.difficulty}</span>
                            {isCompliant ? (
                              <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                                Curriculum Validated
                              </span>
                            ) : isRejected ? (
                              <span className="px-2 py-0.5 rounded bg-rose-100 text-rose-800 border border-rose-300 font-bold">
                                Rejected
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-300 font-bold">
                                Needs Review
                              </span>
                            )}
                            <span className="text-slate-500">{q.topic} • {q.marks} marks • Used in {q.paper_usage_count} paper(s)</span>
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              disabled={idx === 0}
                              onClick={() => handleMoveBankQuestion(idx, -1)}
                              className="p-1 rounded-lg border border-slate-200 hover:bg-slate-50 disabled:opacity-30"
                              title="Move Up"
                            >
                              <ChevronUp className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              disabled={idx === questionBank.length - 1}
                              onClick={() => handleMoveBankQuestion(idx, 1)}
                              className="p-1 rounded-lg border border-slate-200 hover:bg-slate-50 disabled:opacity-30"
                              title="Move Down"
                            >
                              <ChevronDown className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingBankQ({ ...q })}
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 hover:bg-slate-50 px-2 py-1 font-semibold"
                            >
                              <Edit3 className="w-3 h-3" /> Edit
                            </button>
                            <button
                              type="button"
                              disabled={regeneratingQId === q.id}
                              onClick={() => handleRegenerateBankQuestion(q.id)}
                              className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 text-indigo-600 hover:bg-indigo-50 px-2.5 py-1 font-semibold disabled:opacity-50"
                            >
                              <RefreshCw className={`w-3 h-3 ${regeneratingQId === q.id ? 'animate-spin' : ''}`} />
                              {regeneratingQId === q.id ? 'Regenerating...' : 'Regenerate'}
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteBankQuestion(q.id)}
                              className="p-1 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-50"
                              title="Delete Question"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>
                        <p className="font-medium text-slate-900 dark:text-white whitespace-pre-wrap">{q.question_text}</p>
                        {!isCompliant && q.validation_summary?.notes && (
                          <div className="rounded-lg border border-rose-200 bg-rose-50 text-rose-800 px-3 py-2 font-medium">
                            {q.validation_summary.notes}
                          </div>
                        )}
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
                      );
                    })}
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
        {monitoringData && (() => {
          const sum = monitoringData.summary || {};
          const studentList: any[] = monitoringData.students || [];
          const attemptMap = new Map((monitoringData.attempts || []).map((a: any) => [a.student_id, a]));
          const filteredStudents = studentList.filter((s) => {
            if (monitorFilter === 'all') return true;
            if (monitorFilter === 'proctored') return s.camera_proctoring_enabled;
            if (monitorFilter === 'non_proctored') return !s.camera_proctoring_enabled;
            return s.dashboard_status === monitorFilter;
          });
          return (
            <div className="space-y-4">
              {/* Summary Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 text-xs">
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-2.5"><div className="text-slate-500">Assigned</div><div className="text-base font-bold">{sum.total_assigned ?? studentList.length}</div></div>
                <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/40 p-2.5"><div className="text-emerald-700">Proctored</div><div className="text-base font-bold text-emerald-700">{sum.proctored_count ?? 0}</div></div>
                <div className="rounded-xl bg-slate-100 dark:bg-slate-800 p-2.5"><div className="text-slate-600">Non-Proctored</div><div className="text-base font-bold">{sum.non_proctored_count ?? 0}</div></div>
                <div className="rounded-xl bg-amber-50 dark:bg-amber-950/40 p-2.5"><div className="text-amber-700">Pending Cam</div><div className="text-base font-bold text-amber-700">{sum.pending_permission_count ?? 0}</div></div>
                <div className="rounded-xl bg-indigo-50 dark:bg-indigo-950/40 p-2.5"><div className="text-indigo-700">Active</div><div className="text-base font-bold text-indigo-700">{sum.active_count ?? 0}</div></div>
                <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/40 p-2.5"><div className="text-emerald-700">Completed</div><div className="text-base font-bold">{sum.completed_count ?? 0}</div></div>
                <div className="rounded-xl bg-rose-50 dark:bg-rose-950/40 p-2.5"><div className="text-rose-700">Alerts Review</div><div className="text-base font-bold text-rose-700">{sum.alert_count ?? 0}</div></div>
              </div>

              {/* Filter Tabs */}
              <div className="flex flex-wrap gap-1.5 text-xs">
                {[
                  { id: 'all', label: 'All Students' },
                  { id: 'proctored', label: 'Proctored' },
                  { id: 'non_proctored', label: 'Non-Proctored' },
                  { id: 'pending_permission', label: 'Pending Permission' },
                  { id: 'active', label: 'Active' },
                  { id: 'completed', label: 'Completed' },
                  { id: 'alert_for_review', label: 'Alerts for Review' },
                ].map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setMonitorFilter(f.id)}
                    className={`px-2.5 py-1 rounded-lg font-semibold ${
                      monitorFilter === f.id ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>

              {filteredStudents.length === 0 ? (
                <p className="text-xs text-slate-400 py-6 text-center">No students match this monitoring filter.</p>
              ) : (
                <div className="space-y-3">
                  {filteredStudents.map((st: any) => {
                    const att = attemptMap.get(st.student_id) as any;
                    return (
                      <div key={st.student_id} className="rounded-xl border border-slate-200 dark:border-slate-700 p-3.5 text-xs space-y-2">
                        <div className="flex flex-wrap justify-between items-center gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-bold">{st.student_name} ({st.student_code})</span>
                            <span
                              className={`px-2 py-0.5 rounded-full font-bold text-[10px] uppercase ${
                                st.camera_proctoring_enabled
                                  ? 'bg-emerald-100 text-emerald-700'
                                  : 'bg-slate-200 text-slate-700'
                              }`}
                            >
                              {st.camera_proctoring_enabled ? 'Proctored' : 'Non-Proctored'}
                            </span>
                            <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-semibold text-[10px] uppercase">
                              {String(st.dashboard_status || '').replace(/_/g, ' ')}
                            </span>
                          </div>
                          <span className={`px-2 py-0.5 rounded-full font-semibold ${st.flagged ? 'bg-rose-100 text-rose-700' : 'bg-emerald-100 text-emerald-700'}`}>
                            Warnings: {st.warning_count} / {monitoringData.warning_threshold} {st.flagged ? '(ALERT FOR REVIEW)' : ''}
                          </span>
                        </div>

                        <div className="flex flex-wrap gap-2 text-[11px]">
                          <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">Camera: <strong>{st.camera_status}</strong></span>
                          <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">Face: <strong>{st.face_status}</strong></span>
                          <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">Tab Switches: <strong>{st.tab_switch_count ?? 0}</strong></span>
                          {att && (
                            <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">
                              Fullscreen: <strong>{att.fullscreen_active === false ? 'Exited' : 'Active'}</strong>
                            </span>
                          )}
                        </div>

                        {att && att.events && att.events.length > 0 ? (
                          <div className="space-y-1.5 pt-1">
                            {att.events.map((ev: any, idx: number) => (
                              <div key={ev.id || idx} className="flex flex-wrap items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-800/70 text-[11px]">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="font-semibold">{ev.event_type}</span>
                                  <span className="text-slate-400">{new Date(ev.occurred_at).toLocaleTimeString()}</span>
                                  {typeof ev.confidence_score === 'number' && (
                                    <span className="font-mono text-slate-500">Conf {(ev.confidence_score * 100).toFixed(0)}%</span>
                                  )}
                                  {ev.review_status && ev.review_status !== 'pending' && (
                                    <span className={`px-1.5 py-0.5 rounded font-bold uppercase text-[10px] ${
                                      ev.review_status === 'confirmed' ? 'bg-rose-100 text-rose-700' : 'bg-emerald-100 text-emerald-700'
                                    }`}>
                                      {ev.review_status}
                                    </span>
                                  )}
                                </div>
                                {ev.id && ev.review_status === 'pending' && (
                                  <div className="flex gap-1.5">
                                    <button
                                      type="button"
                                      onClick={() => handleReviewMonitoringEvent(ev.id, 'confirmed')}
                                      className="px-2 py-0.5 rounded bg-rose-600 text-white font-semibold hover:bg-rose-700"
                                    >
                                      Confirm
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => handleReviewMonitoringEvent(ev.id, 'dismissed')}
                                      className="px-2 py-0.5 rounded border border-slate-300 bg-white text-slate-700 font-semibold hover:bg-slate-100"
                                    >
                                      Dismiss
                                    </button>
                                  </div>
                                )}
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="text-slate-400">Clean session (no alerts).</div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })()}
      </Modal>

      {/* Edit Exam Question Bank Modal */}
      <Modal
        open={Boolean(editingBankQ)}
        onClose={() => setEditingBankQ(null)}
        size="2xl"
        title="Edit Exam Question"
        onSubmit={handleSaveEditedBankQuestion}
        busy={savingBankQ}
        footer={
          <>
            <button type="button" onClick={() => setEditingBankQ(null)} className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" disabled={savingBankQ} className="rounded-xl bg-indigo-600 text-white px-4 py-2 text-xs font-semibold disabled:opacity-50">
              {savingBankQ ? 'Validating & Saving...' : 'Save Changes'}
            </button>
          </>
        }
      >
        {editingBankQ && (
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="font-semibold block mb-1">Topic</label>
                <input value={editingBankQ.topic || ''} onChange={(e) => setEditingBankQ({ ...editingBankQ, topic: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="font-semibold block mb-1">Difficulty</label>
                <select value={editingBankQ.difficulty || 'easy'} onChange={(e) => setEditingBankQ({ ...editingBankQ, difficulty: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2">
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                </select>
              </div>
              <div>
                <label className="font-semibold block mb-1">Marks</label>
                <input type="number" step="0.5" min={0.5} value={editingBankQ.marks || 1} onChange={(e) => setEditingBankQ({ ...editingBankQ, marks: Number(e.target.value) })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
            </div>
            <div>
              <label className="font-semibold block mb-1">Question Text</label>
              <textarea rows={3} required value={editingBankQ.question_text || ''} onChange={(e) => setEditingBankQ({ ...editingBankQ, question_text: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
            </div>
            {editingBankQ.question_type !== 'coding' ? (
              <div>
                <label className="font-semibold block mb-1">Correct Answer</label>
                <input value={editingBankQ.correct_answer || ''} onChange={(e) => setEditingBankQ({ ...editingBankQ, correct_answer: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
            ) : (
              <div>
                <label className="font-semibold block mb-1">Reference Solution (Validated on Save)</label>
                <textarea rows={5} value={editingBankQ.reference_solution || ''} onChange={(e) => setEditingBankQ({ ...editingBankQ, reference_solution: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2 font-mono" />
              </div>
            )}
          </div>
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
