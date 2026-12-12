import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import Editor from '@monaco-editor/react';
import {
  AlertTriangle,
  Bookmark,
  Camera,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Eraser,
  Lock,
  Maximize2,
  Play,
  RotateCcw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  VideoOff,
  XCircle,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import { ExamSessionData, StudentQuestionView } from '../types';
import {
  analyzeVideoFrame,
  captureEvidenceDataUrl,
  FaceStatus,
  LightingStatus,
  resetProctoringBaseline,
} from '../utils/proctoring';

const DEFAULT_PYTHON_STARTER = '# Write your code here\n';

interface SampleTestCaseResult {
  case_number: number;
  visibility?: string;
  passed: boolean;
  status: string;
  error_type?: string | null;
  execution_time_ms: number;
  stdin_input?: string;
  expected_output?: string;
  actual_output?: string;
  error?: string;
}

interface SecurityAlertState {
  title: string;
  message: string;
  eventType: string;
  warningCount: number;
  threshold: number;
  level: 1 | 2 | 3;
  timestamp: string;
  needsFullscreen?: boolean;
  isFinalWarning?: boolean;
  tabSwitchCount?: number;
  maxTabSwitches?: number;
}

interface SubmissionReceipt {
  attempt_id: string;
  exam_id?: string;
  exam_title?: string;
  course_name?: string;
  student_name?: string;
  student_code?: string;
  status: string;
  display_status?: string;
  evaluation_status?: string;
  submitted_at?: string | null;
  results_released: boolean;
  termination_reason?: string | null;
  tab_switch_count?: number;
  max_tab_switches?: number;
  summary?: {
    obtained_marks: number;
    total_marks: number;
    percentage: number;
    passed: boolean;
  } | null;
}

function getDraftStorageKey(attemptId: string, questionId: string): string {
  return `bit_exam_draft_${attemptId}_${questionId}`;
}

function hasMeaningfulCode(code?: string | null, starter?: string | null): boolean {
  const raw = (code || '').trim();
  if (!raw) return false;
  if (raw === (starter || '').trim() || raw === DEFAULT_PYTHON_STARTER.trim()) return false;
  const executableLines = raw.split(/\r?\n/).filter((ln) => ln.trim() && !ln.trim().startsWith('#'));
  return executableLines.length > 0;
}

function isQuestionAnswered(q: StudentQuestionView): boolean {
  if (q.question_type === 'coding') {
    return hasMeaningfulCode(q.submitted_code, q.starter_code);
  }
  return Boolean(q.selected_option);
}

export const StudentExamRoomPage: React.FC = () => {
  const { attemptId } = useParams<{ attemptId: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { showToast } = useToast();

  const [session, setSession] = useState<ExamSessionData | null>(null);
  const [questions, setQuestions] = useState<StudentQuestionView[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [remainingSeconds, setRemainingSeconds] = useState<number>(0);
  const [loading, setLoading] = useState(true);

  // Coding console state
  const [stdinInput, setStdinInput] = useState('');
  const [runningCode, setRunningCode] = useState(false);
  const [submittingCode, setSubmittingCode] = useState(false);
  const [execOutput, setExecOutput] = useState<{
    stdout: string;
    stderr: string;
    status: string;
    error_type?: string | null;
    execution_time_ms: number;
  } | null>(null);
  const [runSampleEval, setRunSampleEval] = useState<{
    public_passed_tests: number;
    public_total_tests: number;
    execution_time_ms: number;
    public_test_results: SampleTestCaseResult[];
  } | null>(null);
  const [testEvalSummary, setTestEvalSummary] = useState<{
    passed_tests: number;
    total_tests: number;
    public_passed_tests?: number;
    public_total_tests?: number;
    hidden_total_tests?: number;
    hidden_evaluated?: boolean;
    execution_time_ms?: number;
    public_test_results: SampleTestCaseResult[];
  } | null>(null);

  // Monitoring & Camera (VIDEO ONLY - NO AUDIO unless exam enables mic)
  const [cameraOk, setCameraOk] = useState(false);
  const [faceStatus, setFaceStatus] = useState<FaceStatus>('pending');
  const [lightingStatus, setLightingStatus] = useState<LightingStatus>('pending');
  const [cameraObstructed, setCameraObstructed] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState<boolean>(
    typeof document !== 'undefined' ? Boolean(document.fullscreenElement) : false,
  );
  const [warningCount, setWarningCount] = useState(0);
  const [tabSwitchCount, setTabSwitchCount] = useState(0);
  const [securityAlert, setSecurityAlert] = useState<SecurityAlertState | null>(null);
  const [showSubmitConfirm, setShowSubmitConfirm] = useState(false);
  const [submittingExam, setSubmittingExam] = useState(false);
  const [submitErrorMsg, setSubmitErrorMsg] = useState<string | null>(null);
  const [submittedReceipt, setSubmittedReceipt] = useState<SubmissionReceipt | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const expiresAtRef = useRef<number>(0);
  const autoSubmittedRef = useRef(false);
  const lastProctorRef = useRef<{ face: FaceStatus; lighting: LightingStatus; obstructed: boolean }>({
    face: 'pending',
    lighting: 'pending',
    obstructed: false,
  });
  const noFaceStreakRef = useRef<number>(0);
  const offCenterStreakRef = useRef<number>(0);
  const noFaceStartRef = useRef<number | null>(null);
  const prolongedSentRef = useRef(false);
  const camInterruptionStartRef = useRef<number | null>(null);
  const hiddenStartRef = useRef<number | null>(null);
  const lastEvidenceAtRef = useRef<number>(0);
  const lastFocusWarningAtRef = useRef<number>(0);
  const eventCooldownRef = useRef<Record<string, number>>({});
  const codeSaveTimerRef = useRef<number | null>(null);

  const sessionHeaders = useCallback((): Record<string, string> => {
    if (!attemptId) return {};
    const tok = sessionStorage.getItem(`bit_exam_session_${attemptId}`);
    return tok ? { 'X-Exam-Session-Token': tok } : {};
  }, [attemptId]);

  const showWarningModal = useCallback(
    (
      eventType: string,
      title: string,
      message: string,
      wCount: number,
      wThreshold: number,
      needsFullscreen = false,
      tabMeta?: { isFinalWarning?: boolean; tabSwitchCount?: number; maxTabSwitches?: number },
    ) => {
      const reviewFlagThreshold = Math.min(3, wThreshold || 5);
      const level: 1 | 2 | 3 = tabMeta?.isFinalWarning
        ? 3
        : wCount >= reviewFlagThreshold
        ? 3
        : wCount === 2
        ? 2
        : 1;
      setSecurityAlert({
        title,
        message,
        eventType,
        warningCount: wCount,
        threshold: wThreshold || 5,
        level,
        timestamp: new Date().toLocaleTimeString(),
        needsFullscreen,
        isFinalWarning: Boolean(tabMeta?.isFinalWarning),
        tabSwitchCount: tabMeta?.tabSwitchCount,
        maxTabSwitches: tabMeta?.maxTabSwitches,
      });
    },
    [],
  );

  const logMonitoringEvent = useCallback(
    async (
      event_type: string,
      details: Record<string, any> = {},
      duration_seconds?: number,
      alertMeta?: { title: string; message: string; cooldownMs?: number; needsFullscreen?: boolean },
    ) => {
      if (!attemptId || submittedReceipt) return;
      const now = Date.now();
      const cooldown = alertMeta?.cooldownMs ?? 0;
      if (cooldown > 0 && now - (eventCooldownRef.current[event_type] || 0) < cooldown) {
        return;
      }
      if (cooldown > 0) {
        eventCooldownRef.current[event_type] = now;
      }
      try {
        const res = await apiRequest<{
          warning_count?: number;
          warning_threshold?: number;
          tab_switch_count?: number;
          max_tab_switches?: number;
          is_final_warning?: boolean;
          exam_terminated?: boolean;
          auto_submitted?: boolean;
          termination_reason?: string;
          submission_receipt?: SubmissionReceipt;
          flagged_for_review?: boolean;
        }>(`/student/attempts/${attemptId}/monitoring`, {
          method: 'POST',
          headers: sessionHeaders(),
          body: JSON.stringify({ event_type, details, duration_seconds }),
        });
        const nextCount = typeof res.warning_count === 'number' ? res.warning_count : warningCount;
        const nextThreshold = res.warning_threshold || session?.warning_threshold || 5;
        if (typeof res.warning_count === 'number') {
          setWarningCount(res.warning_count);
        }
        if (typeof res.tab_switch_count === 'number') {
          setTabSwitchCount(res.tab_switch_count);
        }
        if (res.exam_terminated && res.submission_receipt) {
          autoSubmittedRef.current = true;
          streamRef.current?.getTracks().forEach((t) => t.stop());
          sessionStorage.removeItem(`bit_exam_session_${attemptId}`);
          if (document.fullscreenElement) {
            document.exitFullscreen?.().catch(() => {});
          }
          setSecurityAlert(null);
          setSubmittedReceipt(res.submission_receipt);
          showToast(
            res.termination_reason || 'Maximum tab switches exceeded (2/2). Examination has ended and was automatically submitted.',
            'error',
          );
          return;
        }
        if (alertMeta) {
          const finalMsg = res.is_final_warning
            ? `FINAL WARNING (${res.tab_switch_count || 1}/${res.max_tab_switches || 2} tab switches): Switching tabs or leaving the exam screen one more time will IMMEDIATELY END and auto-submit your examination!`
            : alertMeta.message;
          const finalTitle = res.is_final_warning ? 'FINAL WARNING: Tab Switch Detected' : alertMeta.title;
          showWarningModal(
            event_type,
            finalTitle,
            finalMsg,
            nextCount,
            nextThreshold,
            Boolean(alertMeta.needsFullscreen),
            {
              isFinalWarning: Boolean(res.is_final_warning),
              tabSwitchCount: res.tab_switch_count,
              maxTabSwitches: res.max_tab_switches,
            },
          );
        }
      } catch {
        if (alertMeta) {
          showWarningModal(
            event_type,
            alertMeta.title,
            alertMeta.message,
            warningCount,
            session?.warning_threshold || 5,
            Boolean(alertMeta.needsFullscreen),
          );
        }
      }
    },
    [attemptId, session?.warning_threshold, sessionHeaders, showToast, showWarningModal, submittedReceipt, warningCount],
  );

  const maybeUploadEvidence = useCallback(
    async (triggerEvent: string) => {
      if (!attemptId || !session?.capture_evidence) return;
      const now = Date.now();
      if (now - lastEvidenceAtRef.current < 30000) return;
      const dataUrl = captureEvidenceDataUrl(videoRef.current);
      if (!dataUrl) return;
      lastEvidenceAtRef.current = now;
      try {
        await apiRequest(`/student/attempts/${attemptId}/evidence`, {
          method: 'POST',
          headers: sessionHeaders(),
          body: JSON.stringify({ event_type: triggerEvent, image_data_url: dataUrl }),
        });
      } catch {
        // Best-effort consented evidence upload
      }
    },
    [attemptId, session?.capture_evidence, sessionHeaders],
  );

  useEffect(() => {
    if (!attemptId) return;
    apiRequest<ExamSessionData>(`/student/attempts/${attemptId}/paper`, {
      headers: sessionHeaders(),
    })
      .then((data) => {
        // Restore any unsaved local coding drafts if server copy is still default starter
        const restoredQuestions = (data.questions || []).map((q) => {
          if (q.question_type !== 'coding') return q;
          const safeStarter = q.starter_code || DEFAULT_PYTHON_STARTER;
          let localDraft: string | null = null;
          try {
            localDraft = localStorage.getItem(getDraftStorageKey(attemptId, q.question_id));
          } catch {
            localDraft = null;
          }
          const serverCode = q.submitted_code;
          const resolvedCode =
            localDraft !== null && (!serverCode || !hasMeaningfulCode(serverCode, safeStarter))
              ? localDraft
              : serverCode ?? safeStarter;
          return {
            ...q,
            starter_code: safeStarter,
            submitted_code: resolvedCode,
          };
        });
        setSession(data);
        setQuestions(restoredQuestions);
        if (data.session_token && !sessionStorage.getItem(`bit_exam_session_${attemptId}`)) {
          sessionStorage.setItem(`bit_exam_session_${attemptId}`, data.session_token);
        }
        if (typeof data.warning_count === 'number') {
          setWarningCount(data.warning_count);
        }
        if (typeof data.tab_switch_count === 'number') {
          setTabSwitchCount(data.tab_switch_count);
        }
        expiresAtRef.current = Date.now() + data.remaining_seconds * 1000;
        setRemainingSeconds(data.remaining_seconds);
      })
      .catch(async (err) => {
        try {
          const receipt = await apiRequest<SubmissionReceipt>(`/student/attempts/${attemptId}/submission`);
          setSubmittedReceipt(receipt);
          return;
        } catch {
          showToast(err.message || 'Unable to load examination session', 'error');
          navigate('/student/dashboard', { replace: true });
        }
      })
      .finally(() => setLoading(false));
  }, [attemptId, navigate, sessionHeaders, showToast]);

  // Camera stream (requests microphone ONLY if exam.require_microphone === true)
  useEffect(() => {
    if (!session || submittedReceipt || session.require_camera_proctoring === false) {
      return;
    }
    let active = true;
    resetProctoringBaseline();
    async function startCam() {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: true,
          audio: Boolean(session?.require_microphone),
        });
        if (!active) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) videoRef.current.srcObject = stream;
        setCameraOk(true);
        if (camInterruptionStartRef.current) {
          const dur = Math.max(1, Math.round((Date.now() - camInterruptionStartRef.current) / 1000));
          camInterruptionStartRef.current = null;
          logMonitoringEvent('camera_restored', { duration_seconds: dur }, dur);
        } else {
          logMonitoringEvent('camera_started');
        }

        const track = stream.getVideoTracks()[0];
        if (track) {
          track.onended = () => {
            setCameraOk(false);
            camInterruptionStartRef.current = Date.now();
            logMonitoringEvent(
              'camera_stopped',
              {},
              undefined,
              {
                title: 'Camera Stream Disconnected',
                message: 'Your webcam feed was interrupted during an active exam. Reconnect your camera immediately.',
                cooldownMs: 15000,
              },
            );
          };
        }
      } catch {
        setCameraOk(false);
        logMonitoringEvent(
          session?.require_microphone ? 'microphone_denied' : 'camera_denied',
          {},
          undefined,
          {
            title: 'Camera Permission Unavailable',
            message: 'Webcam access could not be started or was denied. Ensure your camera permission is enabled.',
            cooldownMs: 20000,
          },
        );
      }
    }
    startCam();
    return () => {
      active = false;
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, [logMonitoringEvent, session?.attempt_id, session?.require_camera_proctoring, session?.require_microphone, submittedReceipt]);

  // Periodic local AI frame analysis with debouncing and cooldowns (no per-frame spam)
  useEffect(() => {
    if (!cameraOk || submittedReceipt || session?.require_camera_proctoring === false) return;
    const detectNo = session?.detect_no_face !== false;
    const detectMulti = session?.detect_multiple_faces !== false;

    const runFrameCheck = async () => {
      const res = await analyzeVideoFrame(videoRef.current);
      if (!res.frameReady) return;
      setFaceStatus(res.faceStatus);
      setLightingStatus(res.lightingStatus);
      setCameraObstructed(res.obstructed);

      const prev = lastProctorRef.current;
      if (res.obstructed) {
        logMonitoringEvent(
          'camera_obstructed',
          { luminance: res.meanLuminance },
          undefined,
          {
            title: 'Camera Obstruction Detected',
            message: 'Your webcam appears covered or obstructed. Please uncover your camera lens immediately.',
            cooldownMs: 25000,
          },
        );
        maybeUploadEvidence('camera_obstructed');
      }
      if (res.sceneChanged) {
        logMonitoringEvent('scene_change', { scene_delta: res.sceneDelta }, undefined, {
          title: 'Camera Environment Changed',
          message: 'A sudden change in camera view was detected and logged for review.',
          cooldownMs: 30000,
        });
        maybeUploadEvidence('scene_change');
      }
      if (res.lightingStatus !== prev.lighting) {
        if (res.lightingStatus === 'dark') {
          logMonitoringEvent('excessive_darkness', { luminance: res.meanLuminance }, undefined, {
            title: 'Camera Feed Too Dark',
            message: 'Room lighting is too dark for clear verification. Please increase lighting immediately.',
            cooldownMs: 25000,
          });
        } else if (res.lightingStatus === 'low_light') {
          logMonitoringEvent('low_light', { luminance: res.meanLuminance });
        } else if (res.lightingStatus === 'overexposed') {
          logMonitoringEvent('overexposure', { luminance: res.meanLuminance });
        } else if (res.lightingStatus === 'ok' && prev.lighting !== 'pending') {
          logMonitoringEvent('lighting_ok', { luminance: res.meanLuminance });
        }
      }

      if (res.faceStatus === 'no_face' && detectNo) {
        noFaceStreakRef.current += 1;
        offCenterStreakRef.current = 0;
        if (!noFaceStartRef.current) {
          noFaceStartRef.current = Date.now();
          prolongedSentRef.current = false;
        } else if (!prolongedSentRef.current && Date.now() - noFaceStartRef.current >= 20000) {
          const dur = Math.round((Date.now() - noFaceStartRef.current) / 1000);
          prolongedSentRef.current = true;
          logMonitoringEvent('prolonged_face_absence', { duration_seconds: dur }, dur, {
            title: 'Prolonged Absence Detected',
            message: 'Your face was absent from the camera frame for over 20 seconds. Stay centered in front of your webcam.',
            cooldownMs: 30000,
          });
          maybeUploadEvidence('prolonged_face_absence');
        } else if (noFaceStreakRef.current === 2) {
          logMonitoringEvent('face_missing', { detector: res.detectorMode }, undefined, {
            title: 'Face Not Visible',
            message: 'Your face is not clearly visible in the webcam frame. Please face your camera directly.',
            cooldownMs: 25000,
          });
        }
      } else if (res.faceStatus === 'off_center' && detectNo) {
        noFaceStreakRef.current = 0;
        offCenterStreakRef.current += 1;
        if (offCenterStreakRef.current >= 2) {
          logMonitoringEvent('face_off_center', { detector: res.detectorMode }, undefined, {
            title: 'Face Position Off-Center',
            message: 'Please remain centered inside the webcam frame and keep attention on the examination.',
            cooldownMs: 30000,
          });
        }
      } else if (res.faceStatus === 'multiple_faces' && detectMulti) {
        noFaceStreakRef.current = 0;
        offCenterStreakRef.current = 0;
        noFaceStartRef.current = null;
        prolongedSentRef.current = false;
        logMonitoringEvent('multiple_faces', { face_count: res.faceCount }, undefined, {
          title: 'Multiple Faces Detected',
          message: 'Multiple people appear in your webcam view. Only the registered candidate may be present.',
          cooldownMs: 20000,
        });
        maybeUploadEvidence('multiple_faces');
      } else if (res.faceStatus === 'single_face') {
        noFaceStreakRef.current = 0;
        offCenterStreakRef.current = 0;
        if (prev.face === 'no_face' && noFaceStartRef.current) {
          const absentSec = Math.max(1, Math.round((Date.now() - noFaceStartRef.current) / 1000));
          logMonitoringEvent('face_restored', { absent_seconds: absentSec }, absentSec);
        } else if (prev.face === 'pending') {
          logMonitoringEvent('face_detected', { detector: res.detectorMode });
        }
        noFaceStartRef.current = null;
        prolongedSentRef.current = false;
      }

      lastProctorRef.current = {
        face: res.faceStatus,
        lighting: res.lightingStatus,
        obstructed: res.obstructed,
      };
    };
    const timer = window.setInterval(runFrameCheck, 4500);
    const initialTimer = window.setTimeout(runFrameCheck, 2000);
    return () => {
      window.clearInterval(timer);
      window.clearTimeout(initialTimer);
    };
  }, [
    cameraOk,
    logMonitoringEvent,
    maybeUploadEvidence,
    session?.detect_multiple_faces,
    session?.detect_no_face,
    session?.require_camera_proctoring,
    submittedReceipt,
  ]);

  // Browser security & supported capture/focus deterrence listeners (honest browser capabilities only)
  useEffect(() => {
    if (!session || submittedReceipt) return;
    const monitorTabs = session.monitor_tab_switch !== false;
    const onVisibility = () => {
      if (!monitorTabs) return;
      if (document.hidden) {
        hiddenStartRef.current = Date.now();
        lastFocusWarningAtRef.current = Date.now();
        logMonitoringEvent('tab_switch', { phase: 'left' }, undefined, {
          title: 'Tab / Window Switch Detected',
          message:
            'You left the examination tab. First switch is your FINAL warning — switching tabs a second time will automatically end your examination.',
          cooldownMs: 1200,
        });
      } else if (hiddenStartRef.current) {
        const dur = Math.max(1, Math.round((Date.now() - hiddenStartRef.current) / 1000));
        hiddenStartRef.current = null;
        logMonitoringEvent('tab_returned', { away_seconds: dur }, dur);
      }
    };
    const onBlur = () => {
      if (!monitorTabs || document.hidden) return;
      if (Date.now() - lastFocusWarningAtRef.current < 2000) return;
      lastFocusWarningAtRef.current = Date.now();
      logMonitoringEvent('window_blur', {}, undefined, {
        title: 'Window Focus Lost',
        message: 'Focus left the examination window (another window or system overlay opened). Keep this window active.',
        cooldownMs: 4000,
      });
    };
    const onFullscreenChange = () => {
      const fs = Boolean(document.fullscreenElement);
      setIsFullscreen(fs);
      if (!fs && session.require_fullscreen !== false) {
        logMonitoringEvent('fullscreen_exit', {}, undefined, {
          title: 'Fullscreen Mode Exited',
          message: 'You exited fullscreen mode during the examination. Re-enter fullscreen immediately.',
          cooldownMs: 3000,
          needsFullscreen: true,
        });
      } else if (fs) {
        logMonitoringEvent('fullscreen_entered');
      }
    };
    const onCopy = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inEditor = Boolean(target?.closest('.monaco-editor') || target?.tagName === 'TEXTAREA');
      if (!inEditor) {
        e.preventDefault();
        logMonitoringEvent('copy_attempt', {}, undefined, {
          title: 'Copy Action Restricted',
          message: 'Copying examination questions or content is blocked and recorded.',
          cooldownMs: 4000,
        });
      }
    };
    const onCut = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inEditor = Boolean(target?.closest('.monaco-editor') || target?.tagName === 'TEXTAREA');
      if (!inEditor) {
        e.preventDefault();
      }
      logMonitoringEvent('cut_attempt', { inside_input: inEditor });
    };
    const onPaste = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inEditor = Boolean(target?.closest('.monaco-editor') || target?.tagName === 'TEXTAREA');
      if (!inEditor) {
        e.preventDefault();
        logMonitoringEvent('paste_attempt', { inside_input: false }, undefined, {
          title: 'Unauthorized Paste Blocked',
          message: 'Pasting outside authorized inputs is blocked and logged.',
          cooldownMs: 4000,
        });
      } else {
        logMonitoringEvent('paste_attempt', { inside_input: true }, undefined, {
          title: 'Clipboard Paste Logged',
          message: 'External clipboard paste into the code editor has been logged for review.',
          cooldownMs: 8000,
        });
      }
    };
    const onBeforePrint = () => {
      logMonitoringEvent('print_attempt', {}, undefined, {
        title: 'Printing Blocked',
        message: 'Printing examination pages is prohibited and has been recorded.',
        cooldownMs: 4000,
      });
    };
    const triggerShortcutDeterrent = (e: KeyboardEvent) => {
      const key = (e.key || '').toLowerCase();
      if (key === 'printscreen') {
        e.preventDefault();
        logMonitoringEvent(
          'screenshot_shortcut_attempt',
          { key: 'PrintScreen' },
          undefined,
          {
            title: 'Screen Capture Shortcut Detected',
            message:
              'A PrintScreen shortcut was detected in the browser. External OS capture cannot be blocked by browsers, and this event has been logged.',
            cooldownMs: 3000,
          },
        );
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && ['s', '3', '4', '5'].includes(key)) {
        logMonitoringEvent(
          'screenshot_shortcut_attempt',
          { shortcut: `ctrl/meta+shift+${key}` },
          undefined,
          {
            title: 'Capture Shortcut Logged',
            message:
              'A potential capture shortcut was pressed in the browser and recorded. External system tools remain subject to review logs.',
            cooldownMs: 3000,
          },
        );
        return;
      }
      if ((e.ctrlKey || e.metaKey) && key === 'p') {
        e.preventDefault();
        logMonitoringEvent('print_attempt', { shortcut: true }, undefined, {
          title: 'Print Shortcut Blocked',
          message: 'Print shortcut (Ctrl/Cmd+P) is disabled during examinations and has been recorded.',
          cooldownMs: 3000,
        });
      }
    };
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      logMonitoringEvent('page_navigation');
      e.preventDefault();
      e.returnValue = '';
    };
    const onContextMenu = (e: MouseEvent) => {
      e.preventDefault();
      logMonitoringEvent('context_menu');
    };

    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('blur', onBlur);
    document.addEventListener('fullscreenchange', onFullscreenChange);
    document.addEventListener('copy', onCopy);
    document.addEventListener('cut', onCut);
    document.addEventListener('paste', onPaste);
    window.addEventListener('beforeprint', onBeforePrint);
    window.addEventListener('keydown', triggerShortcutDeterrent);
    window.addEventListener('keyup', triggerShortcutDeterrent);
    window.addEventListener('beforeunload', onBeforeUnload);
    document.addEventListener('contextmenu', onContextMenu);
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('blur', onBlur);
      document.removeEventListener('fullscreenchange', onFullscreenChange);
      document.removeEventListener('copy', onCopy);
      document.removeEventListener('cut', onCut);
      document.removeEventListener('paste', onPaste);
      window.removeEventListener('beforeprint', onBeforePrint);
      window.removeEventListener('keydown', triggerShortcutDeterrent);
      window.removeEventListener('keyup', triggerShortcutDeterrent);
      window.removeEventListener('beforeunload', onBeforeUnload);
      document.removeEventListener('contextmenu', onContextMenu);
    };
  }, [logMonitoringEvent, session, submittedReceipt]);

  const handleFinalSubmit = useCallback(
    async (isAuto: boolean) => {
      if (!attemptId || submittingExam) return;
      setSubmittingExam(true);
      setSubmitErrorMsg(null);
      try {
        // Flush active question code/selection synchronously before submitting
        const activeQ = questions[currentIndex];
        if (activeQ) {
          await apiRequest(`/student/attempts/${attemptId}/answers`, {
            method: 'POST',
            headers: sessionHeaders(),
            body: JSON.stringify({
              question_id: activeQ.question_id,
              selected_option: activeQ.selected_option,
              selected_options: activeQ.selected_options,
              text_answer: activeQ.text_answer,
              submitted_code: activeQ.submitted_code,
              marked_for_review: activeQ.marked_for_review,
              visited: true,
            }),
          }).catch(() => {});
        }

        const res = await apiRequest<SubmissionReceipt>(
          `/student/attempts/${attemptId}/submit?auto_submitted=${isAuto}`,
          { method: 'POST', headers: sessionHeaders() },
        );
        streamRef.current?.getTracks().forEach((t) => t.stop());
        sessionStorage.removeItem(`bit_exam_session_${attemptId}`);
        questions.forEach((q) => {
          try {
            localStorage.removeItem(getDraftStorageKey(attemptId, q.question_id));
          } catch {
            // ignore storage errors
          }
        });
        if (document.fullscreenElement) {
          document.exitFullscreen?.().catch(() => {});
        }
        setSecurityAlert(null);
        setSubmittedReceipt(res);
        showToast(
          isAuto ? 'Time expired! Examination automatically submitted.' : 'Examination submitted successfully!',
          'success',
        );
      } catch (err: any) {
        if (isAuto) autoSubmittedRef.current = false;
        const msg = err.message || 'Submission failed. Please check your connection and retry.';
        setSubmitErrorMsg(msg);
        showToast(msg, 'error');
      } finally {
        setSubmittingExam(false);
        setShowSubmitConfirm(false);
      }
    },
    [attemptId, currentIndex, questions, sessionHeaders, showToast, submittingExam],
  );

  // Server-synced countdown timer
  useEffect(() => {
    if (!session || submittedReceipt) return;
    const interval = setInterval(() => {
      const secs = Math.max(0, Math.floor((expiresAtRef.current - Date.now()) / 1000));
      setRemainingSeconds(secs);
      if (secs === 300) {
        showToast('5 minutes remaining! Please review and submit your answers.', 'info');
      }
      if (secs === 0 && !autoSubmittedRef.current) {
        autoSubmittedRef.current = true;
        handleFinalSubmit(true);
      }
    }, 1000);
    return () => clearInterval(interval);
  }, [session, handleFinalSubmit, showToast, submittedReceipt]);

  const currentQ = questions[currentIndex];

  // Pre-fill Custom Stdin Input with Sample #1 whenever switching to a coding question
  useEffect(() => {
    if (!currentQ || currentQ.question_type !== 'coding') {
      setStdinInput('');
      return;
    }
    const firstSample = currentQ.public_test_cases?.[0]?.input ?? '';
    setStdinInput(firstSample);
  }, [currentQ?.question_id, currentQ?.question_type]);

  const persistAnswer = useCallback(
    async (q: StudentQuestionView, patch: Partial<StudentQuestionView>) => {
      if (!attemptId) return;
      try {
        const res = await apiRequest<{ warning_count?: number }>(`/student/attempts/${attemptId}/answers`, {
          method: 'POST',
          headers: sessionHeaders(),
          body: JSON.stringify({
            question_id: q.question_id,
            selected_option: patch.selected_option !== undefined ? patch.selected_option : q.selected_option,
            selected_options: patch.selected_options !== undefined ? patch.selected_options : q.selected_options,
            text_answer: patch.text_answer !== undefined ? patch.text_answer : q.text_answer,
            submitted_code: patch.submitted_code !== undefined ? patch.submitted_code : q.submitted_code,
            marked_for_review: patch.marked_for_review !== undefined ? patch.marked_for_review : q.marked_for_review,
            visited: true,
          }),
        });
        if (typeof res.warning_count === 'number') {
          setWarningCount(res.warning_count);
        }
      } catch {
        // Silent retry on next save
      }
    },
    [attemptId, sessionHeaders],
  );

  useEffect(() => {
    if (!currentQ || currentQ.question_type !== 'coding') return;
    const t = setInterval(() => {
      persistAnswer(currentQ, {
        submitted_code: currentQ.submitted_code,
      });
    }, 10000);
    return () => clearInterval(t);
  }, [currentQ, persistAnswer]);

  const updateCurrentQuestion = (patch: Partial<StudentQuestionView>, immediateSave = false) => {
    if (attemptId && currentQ && patch.submitted_code !== undefined) {
      try {
        localStorage.setItem(getDraftStorageKey(attemptId, currentQ.question_id), patch.submitted_code ?? '');
      } catch {
        // ignore storage quota
      }
      if (!immediateSave) {
        if (codeSaveTimerRef.current) window.clearTimeout(codeSaveTimerRef.current);
        const snapQ = currentQ;
        const snapCode = patch.submitted_code;
        codeSaveTimerRef.current = window.setTimeout(() => {
          persistAnswer(snapQ, { submitted_code: snapCode });
        }, 1200);
      }
    }
    setQuestions((prev) =>
      prev.map((item, idx) => (idx === currentIndex ? { ...item, ...patch, visited: true } : item)),
    );
    if (immediateSave && currentQ) {
      if (codeSaveTimerRef.current) window.clearTimeout(codeSaveTimerRef.current);
      persistAnswer(currentQ, patch);
    }
  };

  useEffect(() => {
    return () => {
      if (codeSaveTimerRef.current) window.clearTimeout(codeSaveTimerRef.current);
    };
  }, []);

  const goToQuestion = (idx: number) => {
    if (!session?.allow_navigation && idx < currentIndex) {
      showToast('Backward navigation is disabled for this exam.', 'info');
      return;
    }
    if (currentQ) {
      if (codeSaveTimerRef.current) window.clearTimeout(codeSaveTimerRef.current);
      persistAnswer(currentQ, { visited: true, submitted_code: currentQ.submitted_code });
    }
    setCurrentIndex(idx);
    setExecOutput(null);
    setRunSampleEval(null);
    setTestEvalSummary(null);
    setQuestions((prev) => prev.map((q, i) => (i === idx ? { ...q, visited: true } : q)));
  };

  const handleRunCode = async () => {
    if (!attemptId || !currentQ) return;
    setRunningCode(true);
    setExecOutput(null);
    setRunSampleEval(null);
    try {
      const code = currentQ.submitted_code || '';
      await persistAnswer(currentQ, { submitted_code: code });
      const res = await apiRequest<any>(`/student/attempts/${attemptId}/run-code`, {
        method: 'POST',
        headers: sessionHeaders(),
        body: JSON.stringify({
          question_id: currentQ.question_id,
          source_code: code,
          stdin_input: stdinInput,
        }),
      });
      setExecOutput(res);
      if (res.sample_test_evaluation) {
        setRunSampleEval(res.sample_test_evaluation);
      }
    } catch (err: any) {
      showToast(err.message || 'Execution failed', 'error');
    } finally {
      setRunningCode(false);
    }
  };

  const handleSubmitCode = async () => {
    if (!attemptId || !currentQ) return;
    setSubmittingCode(true);
    setTestEvalSummary(null);
    try {
      const code = currentQ.submitted_code || '';
      await persistAnswer(currentQ, { submitted_code: code });
      const res = await apiRequest<any>(`/student/attempts/${attemptId}/submit-code`, {
        method: 'POST',
        headers: sessionHeaders(),
        body: JSON.stringify({
          question_id: currentQ.question_id,
          source_code: code,
        }),
      });
      setTestEvalSummary(res);
      const pubPassed = res.public_passed_tests ?? 0;
      const pubTotal = res.public_total_tests ?? res.public_test_results?.length ?? 0;
      showToast(`Answer saved & evaluated (${pubPassed}/${pubTotal} sample tests passed; hidden tests evaluated on server).`, 'success');
    } catch (err: any) {
      showToast(err.message || 'Code submission failed', 'error');
    } finally {
      setSubmittingCode(false);
    }
  };

  const watermarkCells = useMemo(() => {
    const label = `${user?.full_name || 'Candidate'} • ${user?.student_code || 'BIT'} • ${(attemptId || '').slice(0, 8)}`;
    return Array.from({ length: 12 }, () => label);
  }, [attemptId, user?.full_name, user?.student_code]);

  const formatTimer = (secs: number) => {
    const h = Math.floor(secs / 3600);
    const m = Math.floor((secs % 3600) / 60);
    const s = secs % 60;
    return [h > 0 ? String(h).padStart(2, '0') : null, String(m).padStart(2, '0'), String(s).padStart(2, '0')]
      .filter(Boolean)
      .join(':');
  };

  if (loading) return <LoadingSpinner label="Preparing your examination environment..." />;

  if (submittedReceipt) {
    const formattedTime = submittedReceipt.submitted_at
      ? new Date(submittedReceipt.submitted_at).toLocaleString(undefined, {
          year: 'numeric',
          month: 'short',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        })
      : new Date().toLocaleString();

    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4">
        <div className="max-w-lg w-full rounded-3xl bg-slate-900 border border-slate-800 p-8 shadow-2xl space-y-6 text-center">
          <div className="w-16 h-16 mx-auto rounded-2xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 flex items-center justify-center">
            <ShieldCheck className="w-9 h-9" />
          </div>
          <div className="space-y-2">
            <p className={`text-xs font-bold uppercase tracking-widest ${submittedReceipt.termination_reason ? 'text-rose-400' : 'text-emerald-400'}`}>
              {submittedReceipt.termination_reason
                ? 'EXAMINATION ENDED & AUTO-SUBMITTED'
                : 'EXAMINATION SUBMITTED SUCCESSFULLY'}
            </p>
            <h1 className="text-2xl font-bold text-white">
              {submittedReceipt.termination_reason
                ? 'Your examination has ended automatically.'
                : 'Your examination has been submitted.'}
            </h1>
            {submittedReceipt.exam_title && (
              <p className="text-sm text-slate-400">
                {submittedReceipt.exam_title} {submittedReceipt.course_name ? `• ${submittedReceipt.course_name}` : ''}
              </p>
            )}
          </div>

          {submittedReceipt.termination_reason && (
            <div className="rounded-2xl bg-rose-500/10 border border-rose-500/40 p-3.5 text-xs text-rose-200 text-left space-y-1">
              <p className="font-bold text-rose-300 uppercase tracking-wide">Automatic Termination Reason</p>
              <p>{submittedReceipt.termination_reason}</p>
            </div>
          )}

          <div className="rounded-2xl bg-slate-950/80 border border-slate-800 p-4 text-xs space-y-2.5 text-left">
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">Submission Time:</span>
              <span className="font-mono font-semibold text-white">{formattedTime}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">Status:</span>
              <span className="inline-flex items-center gap-1.5 font-semibold text-emerald-400">
                Completed ({submittedReceipt.status === 'auto_submitted' ? 'Auto Submitted' : 'Submitted'})
              </span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">Attempt ID:</span>
              <span className="font-mono text-slate-300">{submittedReceipt.attempt_id.slice(0, 12)}</span>
            </div>
          </div>

          <div className="space-y-1 text-xs text-slate-400 leading-relaxed">
            <p className="text-slate-200 font-medium">Your answers have been saved successfully.</p>
            <p>
              {submittedReceipt.results_released
                ? 'Your released score summary is shown below.'
                : 'Results will be available once released by your instructor.'}
            </p>
          </div>

          {submittedReceipt.results_released && submittedReceipt.summary && (
            <div className="rounded-2xl bg-indigo-950/50 border border-indigo-500/30 p-4 text-sm space-y-1">
              <div className="text-xs text-indigo-300 font-semibold uppercase">Released Score</div>
              <div className="text-xl font-bold text-white">
                {submittedReceipt.summary.obtained_marks} / {submittedReceipt.summary.total_marks} ({submittedReceipt.summary.percentage}%)
              </div>
              <div className={`text-xs font-bold ${submittedReceipt.summary.passed ? 'text-emerald-400' : 'text-rose-400'}`}>
                {submittedReceipt.summary.passed ? 'PASSED' : 'NEEDS IMPROVEMENT'}
              </div>
            </div>
          )}

          <div className="flex flex-col sm:flex-row gap-3 pt-2">
            {submittedReceipt.results_released && (
              <button
                type="button"
                onClick={() => navigate(`/student/results/${submittedReceipt.attempt_id}`, { replace: true })}
                className="flex-1 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white py-2.5 text-sm font-semibold transition"
              >
                View Results
              </button>
            )}
            <button
              type="button"
              onClick={() => navigate('/student/dashboard', { replace: true })}
              className="flex-1 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white py-2.5 text-sm font-semibold transition"
            >
              Return to Student Dashboard
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (!session || !currentQ) return null;

  const answeredCount = questions.filter(isQuestionAnswered).length;
  const threshold = session.warning_threshold || 5;

  const renderSampleTestCards = (results: SampleTestCaseResult[]) => (
    <div className="space-y-2">
      {results.map((tr) => (
        <div
          key={tr.case_number}
          className={`rounded-xl border p-3 text-xs space-y-2 ${
            tr.passed
              ? 'border-emerald-500/30 bg-emerald-950/25'
              : 'border-rose-500/35 bg-rose-950/30'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-slate-200 flex items-center gap-1.5">
              {tr.passed ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              ) : (
                <XCircle className="w-4 h-4 text-rose-400 shrink-0" />
              )}
              Sample Test Case {tr.case_number} &ndash;{' '}
              <span className={tr.passed ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
                {tr.passed ? 'PASSED' : 'FAILED'}
              </span>
            </span>
            <span className="text-[11px] font-mono text-slate-400">
              {tr.error_type && !tr.passed ? `${tr.error_type} • ` : ''}
              {tr.execution_time_ms} ms
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 font-mono text-[11px]">
            <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-2">
              <div className="text-slate-400 mb-0.5">Input</div>
              <pre className="whitespace-pre-wrap text-slate-200">{tr.stdin_input || '(empty)'}</pre>
            </div>
            <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-2">
              <div className="text-slate-400 mb-0.5">Expected Output</div>
              <pre className="whitespace-pre-wrap text-emerald-300">{tr.expected_output || '(empty)'}</pre>
            </div>
            <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-2">
              <div className="text-slate-400 mb-0.5">Actual Output</div>
              <pre className={`whitespace-pre-wrap ${tr.passed ? 'text-emerald-300' : 'text-rose-300'}`}>
                {tr.actual_output || '(empty)'}
              </pre>
            </div>
          </div>
          {!tr.passed && tr.error && (
            <pre className="rounded-lg bg-rose-950/60 border border-rose-500/30 p-2 text-[11px] font-mono text-rose-200 whitespace-pre-wrap">
              {tr.error}
            </pre>
          )}
        </div>
      ))}
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-slate-100 dark:bg-slate-950 text-slate-900 dark:text-slate-100 select-none exam-no-print relative overflow-x-hidden">
      {/* Subtle Student Identity Watermark Overlay */}
      <div
        aria-hidden="true"
        className="pointer-events-none select-none fixed inset-0 z-10 overflow-hidden opacity-[0.045] dark:opacity-[0.055] grid grid-cols-3 gap-12 -rotate-12 scale-110"
      >
        {watermarkCells.map((txt, idx) => (
          <div key={idx} className="flex items-center justify-center font-mono text-xs font-bold tracking-wider whitespace-nowrap">
            {txt}
          </div>
        ))}
      </div>

      <header className="h-14 bg-navy-950 text-white px-4 flex items-center justify-between border-b border-white/10 relative z-20">
        <div className="flex items-center gap-3 min-w-0">
          <span className="font-bold text-sm truncate">{session.exam_title}</span>
          <span className="hidden md:inline text-xs text-indigo-300">BrightInfoTech Proctored Exam</span>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => document.documentElement.requestFullscreen?.().catch(() => {})}
            className="hidden sm:inline-flex items-center gap-1 rounded-lg bg-white/10 hover:bg-white/20 px-2.5 py-1 text-xs"
          >
            <Maximize2 className="w-3.5 h-3.5" /> Fullscreen
          </button>
          <div
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1 font-mono font-bold text-sm ${
              remainingSeconds <= 300 ? 'bg-rose-600 animate-pulse' : 'bg-indigo-600'
            }`}
          >
            <Clock className="w-4 h-4" />
            {formatTimer(remainingSeconds)}
          </div>
        </div>
      </header>

      <div className="bg-slate-900/90 text-slate-300 border-b border-slate-800 px-4 py-1.5 text-[11px] flex flex-wrap items-center justify-between gap-2 relative z-20">
        <span className="flex items-center gap-1.5">
          <Lock className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
          Monitored Session &bull; Right-click, copy, and print disabled; tab switches, focus loss, and webcam checks are logged.
        </span>
        <span className="font-mono text-slate-400">
          Candidate: {user?.full_name} ({user?.student_code})
        </span>
      </div>

      {session.require_fullscreen !== false && !isFullscreen && (
        <div className="bg-amber-50 dark:bg-amber-950/60 border-b border-amber-200 dark:border-amber-900 px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-900 dark:text-amber-200 relative z-20">
          <span className="font-medium">
            Fullscreen mode is recommended/enforced for integrity monitoring. Exiting fullscreen is recorded.
          </span>
          <button
            type="button"
            onClick={() => document.documentElement.requestFullscreen?.().catch(() => {})}
            className="rounded-lg bg-amber-600 hover:bg-amber-700 text-white px-3 py-1 font-semibold"
          >
            Enter Fullscreen
          </button>
        </div>
      )}

      {submitErrorMsg && (
        <div className="bg-rose-950/80 border-b border-rose-500/40 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-200 relative z-20">
          <span>
            <strong>Submission did not complete:</strong> {submitErrorMsg} Your answers remain preserved &mdash; please retry.
          </span>
          <button
            type="button"
            onClick={() => handleFinalSubmit(false)}
            disabled={submittingExam}
            className="rounded-lg bg-rose-600 hover:bg-rose-700 text-white px-3 py-1 font-semibold"
          >
            Retry Submit
          </button>
        </div>
      )}

      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-4 p-4 max-w-[1640px] w-full mx-auto relative z-20">
        <aside className="lg:col-span-3 xl:col-span-2 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 flex flex-col justify-between h-fit lg:sticky lg:top-4">
          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">Questions ({questions.length})</h2>
            <div className="grid grid-cols-5 sm:grid-cols-8 lg:grid-cols-4 gap-2">
              {questions.map((q, idx) => {
                const isAnswered = isQuestionAnswered(q);
                const isActive = idx === currentIndex;
                let cls = 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300';
                if (q.marked_for_review) cls = 'bg-amber-100 text-amber-800 border-amber-400';
                else if (isAnswered) cls = 'bg-emerald-500 text-white';
                else if (q.visited) cls = 'bg-rose-100 text-rose-700';

                return (
                  <button
                    key={q.question_id}
                    type="button"
                    onClick={() => goToQuestion(idx)}
                    className={`h-9 rounded-lg text-xs font-bold border transition ${cls} ${
                      isActive ? 'ring-2 ring-indigo-500 ring-offset-1 ring-offset-slate-900' : 'border-transparent'
                    }`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>

            <div className="mt-5 space-y-1.5 text-[11px] text-slate-500 dark:text-slate-400">
              <div className="flex items-center gap-2"><span className="w-3 h-3 rounded bg-emerald-500 inline-block" /> Answered</div>
              <div className="flex items-center gap-2"><span className="w-3 h-3 rounded bg-amber-200 inline-block" /> Marked for Review</div>
              <div className="flex items-center gap-2"><span className="w-3 h-3 rounded bg-rose-200 inline-block" /> Not Answered</div>
              <div className="flex items-center gap-2"><span className="w-3 h-3 rounded bg-slate-200 dark:bg-slate-700 inline-block" /> Not Visited</div>
            </div>
          </div>
        </aside>

        <section className="lg:col-span-6 xl:col-span-7 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 sm:p-6 flex flex-col justify-between gap-5 min-w-0">
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100 dark:border-slate-800">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-bold text-indigo-500">Question {currentIndex + 1} of {questions.length}</span>
                <span className="px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 uppercase font-semibold">
                  {currentQ.question_type === 'output_based' ? 'Output Prediction' : currentQ.question_type === 'coding' ? 'Coding' : 'MCQ'}
                </span>
                <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300 font-medium">
                  {currentQ.topic}
                </span>
                <span
                  className={`px-2.5 py-0.5 rounded-full capitalize font-semibold ${
                    currentQ.difficulty === 'hard'
                      ? 'bg-rose-500/15 text-rose-400'
                      : currentQ.difficulty === 'medium'
                      ? 'bg-amber-500/15 text-amber-400'
                      : 'bg-emerald-500/15 text-emerald-400'
                  }`}
                >
                  {currentQ.difficulty}
                </span>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs font-bold text-slate-600 dark:text-slate-300">{currentQ.marks} Marks</span>
                <button
                  type="button"
                  onClick={() => updateCurrentQuestion({ marked_for_review: !currentQ.marked_for_review }, true)}
                  className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold border ${
                    currentQ.marked_for_review
                      ? 'bg-amber-100 border-amber-300 text-amber-800'
                      : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'
                  }`}
                >
                  <Bookmark className="w-3.5 h-3.5" /> {currentQ.marked_for_review ? 'Marked' : 'Mark Review'}
                </button>
              </div>
            </div>

            <div className="text-base font-medium leading-relaxed whitespace-pre-line">{currentQ.question_text}</div>

            {currentQ.question_type === 'output_based' && currentQ.code_snippet && (
              <div className="rounded-xl overflow-hidden border border-slate-700 bg-slate-950">
                <div className="px-3.5 py-1.5 bg-slate-900 border-b border-slate-800 text-[11px] font-mono text-slate-400">
                  Python 3 &bull; Read-Only Code Snippet
                </div>
                <pre className="p-4 text-xs font-mono text-slate-100 overflow-x-auto leading-relaxed">
                  {currentQ.code_snippet}
                </pre>
              </div>
            )}

            {currentQ.question_type !== 'output_based' && currentQ.question_type !== 'coding' && currentQ.code_snippet && (
              <pre className="rounded-xl bg-slate-950 text-slate-100 border border-slate-800 p-4 text-xs font-mono overflow-x-auto leading-relaxed">
                {currentQ.code_snippet}
              </pre>
            )}

            {/* Question-Type Renderers (Strictly MCQ, Output Prediction, Coding) */}
            {currentQ.question_type !== 'coding' ? (
              <div className="space-y-2.5 pt-2">
                {currentQ.options.map((opt, idx) => {
                  const selected = currentQ.selected_option === opt;
                  return (
                    <label
                      key={idx}
                      onClick={() => updateCurrentQuestion({ selected_option: opt }, true)}
                      className={`flex items-center gap-3 rounded-xl border p-3.5 cursor-pointer transition text-sm ${
                        selected
                          ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-950/60 font-semibold'
                          : 'border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/50'
                      }`}
                    >
                      <input
                        type="radio"
                        name={`q_${currentQ.question_id}`}
                        checked={selected}
                        onChange={() => {}}
                        className="accent-indigo-600"
                      />
                      <span className="font-mono text-xs text-slate-400 mr-1">{String.fromCharCode(65 + idx)}.</span>
                      <span className="whitespace-pre-wrap">{opt}</span>
                    </label>
                  );
                })}
              </div>
            ) : (
              <div className="space-y-4 select-text">
                {(currentQ.input_description || currentQ.output_description || currentQ.constraints) && (
                  <div className="rounded-xl bg-indigo-50/50 dark:bg-indigo-950/30 border border-indigo-100 dark:border-indigo-900 p-3.5 space-y-2 text-xs">
                    {currentQ.input_description && (
                      <div>
                        <strong className="text-indigo-700 dark:text-indigo-300 block mb-0.5">Input Format:</strong>
                        <p className="whitespace-pre-line text-slate-700 dark:text-slate-200">{currentQ.input_description}</p>
                      </div>
                    )}
                    {currentQ.output_description && (
                      <div>
                        <strong className="text-indigo-700 dark:text-indigo-300 block mb-0.5">Output Format:</strong>
                        <p className="whitespace-pre-line text-slate-700 dark:text-slate-200">{currentQ.output_description}</p>
                      </div>
                    )}
                    {currentQ.constraints && (
                      <div>
                        <strong className="text-indigo-700 dark:text-indigo-300">Constraints:</strong>{' '}
                        <span className="font-mono whitespace-pre-line">{currentQ.constraints}</span>
                      </div>
                    )}
                    <div className="pt-1 border-t border-indigo-200/60 dark:border-indigo-900/60 text-[11px] text-indigo-700/90 dark:text-indigo-300/90">
                      Stdin Tip: Each test case runs separately via <code className="font-mono">input()</code> / <code className="font-mono">sys.stdin.read()</code>. Keep <code className="font-mono">input()</code> empty (no prompt text).
                    </div>
                  </div>
                )}

                {currentQ.public_test_cases.length > 0 && (
                  <div className="rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-800 p-3.5 space-y-2 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-600 dark:text-slate-300">Public Sample Test Cases</span>
                      <span className="text-[11px] text-slate-400">Exact line breaks preserved below</span>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      {currentQ.public_test_cases.map((tc, i) => (
                        <div key={i} className="rounded-lg bg-white dark:bg-slate-950/80 border border-slate-200 dark:border-slate-700 p-2.5 font-mono text-[11px] space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-slate-400 font-semibold">Sample #{i + 1}</span>
                            <button
                              type="button"
                              onClick={() => setStdinInput(tc.input || '')}
                              className="text-[10px] font-sans font-semibold px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-400 hover:bg-indigo-500/25 transition"
                            >
                              Load into Stdin
                            </button>
                          </div>
                          <div>
                            <div className="text-slate-400 mb-0.5">Input:</div>
                            <pre className="whitespace-pre-wrap rounded bg-slate-100 dark:bg-slate-900/90 px-2 py-1 text-slate-800 dark:text-slate-100">{tc.input || '(none)'}</pre>
                          </div>
                          <div>
                            <div className="text-slate-400 mb-0.5">Expected Output:</div>
                            <pre className="whitespace-pre-wrap rounded bg-slate-100 dark:bg-slate-900/90 px-2 py-1 text-emerald-600 dark:text-emerald-400">{tc.expected_output}</pre>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/25 p-3 text-xs space-y-2">
                  <div className="font-semibold text-emerald-700 dark:text-emerald-300">
                    Quick Guide for First-Time Python Coding
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px] text-slate-700 dark:text-slate-300">
                    <div className="rounded-lg bg-white/80 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-800 p-2">
                      <strong>1. Read Input:</strong> Use <code className="font-mono">input()</code> with empty parentheses — never write prompt text like <code className="font-mono">input("Enter:")</code>.
                    </div>
                    <div className="rounded-lg bg-white/80 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-800 p-2">
                      <strong>2. Test with Run Code:</strong> Click <strong>Run Code</strong> to check your output against Sample #1 &amp; #2 without submitting.
                    </div>
                    <div className="rounded-lg bg-white/80 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-800 p-2">
                      <strong>3. Save with Submit Answer:</strong> When tests pass, click <strong>Submit Answer</strong> to save &amp; grade this question.
                    </div>
                  </div>
                  <div className="text-[11px] font-mono text-slate-600 dark:text-slate-400">
                    Common patterns: <span className="text-indigo-600 dark:text-indigo-300">n = int(input())</span> &bull;{' '}
                    <span className="text-indigo-600 dark:text-indigo-300">nums = list(map(int, input().split()))</span> &bull;{' '}
                    <span className="text-indigo-600 dark:text-indigo-300">s = set(map(int, input().split()))</span>
                  </div>
                </div>

                <div className="rounded-xl overflow-hidden border border-slate-300 dark:border-slate-700">
                  <div className="bg-slate-900 text-slate-200 px-3.5 py-2 flex flex-wrap items-center justify-between gap-2 text-xs border-b border-slate-800">
                    <span className="font-mono font-semibold">main.py (Python 3)</span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => updateCurrentQuestion({ submitted_code: '' }, true)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200"
                      >
                        <Eraser className="w-3 h-3" /> Clear
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          updateCurrentQuestion(
                            { submitted_code: currentQ.starter_code || DEFAULT_PYTHON_STARTER },
                            true,
                          )
                        }
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200"
                      >
                        <RotateCcw className="w-3 h-3" /> Reset
                      </button>
                    </div>
                  </div>
                  <Editor
                    height="380px"
                    defaultLanguage="python"
                    theme="vs-dark"
                    value={currentQ.submitted_code ?? currentQ.starter_code ?? DEFAULT_PYTHON_STARTER}
                    onChange={(val) => updateCurrentQuestion({ submitted_code: val ?? '' }, false)}
                    options={{
                      minimap: { enabled: false },
                      fontSize: 13,
                      lineNumbers: 'on',
                      tabSize: 4,
                      insertSpaces: true,
                      autoIndent: 'full',
                      scrollBeyondLastLine: false,
                      wordWrap: 'on',
                      padding: { top: 12, bottom: 12 },
                      automaticLayout: true,
                    }}
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium mb-1">
                      Custom Stdin Input <span className="text-[11px] text-slate-400">(click 'Load into Stdin' above or type custom input lines)</span>
                    </label>
                    <textarea
                      rows={2}
                      value={stdinInput}
                      onChange={(e) => setStdinInput(e.target.value)}
                      placeholder="Enter test input lines..."
                      className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-xs p-2.5"
                    />
                  </div>
                  <div className="flex items-end gap-2">
                    <button
                      type="button"
                      disabled={runningCode || submittingCode}
                      onClick={handleRunCode}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white py-2.5 text-xs font-semibold transition disabled:opacity-50"
                      title="Test your code against Custom Stdin and Sample Cases without submitting"
                    >
                      <Play className="w-3.5 h-3.5" /> {runningCode ? 'Running...' : 'Run Code'}
                    </button>
                    <button
                      type="button"
                      disabled={submittingCode || runningCode}
                      onClick={handleSubmitCode}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white py-2.5 text-xs font-semibold transition disabled:opacity-50"
                      title="Save and grade your coding answer against all test cases"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> {submittingCode ? 'Evaluating...' : 'Submit Answer'}
                    </button>
                  </div>
                </div>

                {execOutput && (
                  <div className="rounded-xl bg-slate-950 border border-slate-800 text-slate-100 p-3.5 font-mono text-xs space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-slate-400 border-b border-slate-800 pb-2">
                      <span className="flex items-center gap-1.5">
                        <Terminal className="w-3.5 h-3.5 text-indigo-400" />
                        Execution Status:{' '}
                        <span className={execOutput.error_type ? 'text-rose-400 font-semibold' : 'text-emerald-400 font-semibold'}>
                          {execOutput.error_type || execOutput.status}
                        </span>
                      </span>
                      <span>{execOutput.execution_time_ms} ms</span>
                    </div>
                    {execOutput.stdout && (
                      <div>
                        <div className="text-[10px] uppercase tracking-wider text-slate-400 mb-1">Program Output</div>
                        <pre className="text-emerald-300 whitespace-pre-wrap">{execOutput.stdout}</pre>
                      </div>
                    )}
                    {execOutput.stderr && (
                      <div className="space-y-1.5">
                        <div className="text-[10px] uppercase tracking-wider text-rose-400 mb-1">
                          {execOutput.error_type || 'Error Details'}
                        </div>
                        <pre className="text-rose-300 whitespace-pre-wrap">{execOutput.stderr}</pre>
                        <div className="font-sans text-[11px] rounded-lg bg-amber-500/10 border border-amber-500/30 px-2.5 py-1.5 text-amber-200">
                          {execOutput.stderr.includes('EOFError')
                            ? 'Hint: EOFError means your code called input() more times than the number of lines in Custom Stdin Input. Check Input Format or click "Load into Stdin".'
                            : execOutput.stderr.includes('SyntaxError') || execOutput.stderr.includes('IndentationError')
                            ? 'Hint: Check for missing colons (:), unclosed brackets (), or extra/missing indentation spaces.'
                            : 'Hint: Read the line number above and compare how many values your code reads vs the Sample Input format.'}
                        </div>
                      </div>
                    )}
                    {!execOutput.stdout && !execOutput.stderr && <div className="text-slate-500">(no output produced)</div>}
                  </div>
                )}

                {runSampleEval && !testEvalSummary && (
                  <div className="rounded-xl border border-indigo-500/30 bg-slate-900/80 p-4 text-xs space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="font-bold text-sm text-white">Test Evaluation (Dry Run)</div>
                        <div className="text-slate-400 mt-0.5">
                          Overall: <strong className="text-indigo-300">{runSampleEval.public_passed_tests} / {runSampleEval.public_total_tests} Sample Tests Passed</strong> &bull; {runSampleEval.execution_time_ms} ms
                        </div>
                      </div>
                      <span className="px-2.5 py-0.5 rounded-full bg-indigo-500/15 text-indigo-300 text-[11px] font-semibold">
                        Code Not Submitted Yet
                      </span>
                    </div>
                    {renderSampleTestCards(runSampleEval.public_test_results || [])}
                  </div>
                )}

                {testEvalSummary && (
                  <div className="rounded-xl border border-emerald-500/30 bg-slate-900/90 p-4 text-xs space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="font-bold text-sm text-white">Test Evaluation &amp; Server Grading</div>
                        <div className="text-slate-300 mt-0.5">
                          Public Sample Tests:{' '}
                          <strong className="text-emerald-400">
                            {testEvalSummary.public_passed_tests ?? testEvalSummary.public_test_results.filter((t) => t.passed).length} /{' '}
                            {testEvalSummary.public_total_tests ?? testEvalSummary.public_test_results.length} Passed
                          </strong>
                          {typeof testEvalSummary.execution_time_ms === 'number' && ` • ${testEvalSummary.execution_time_ms} ms`}
                        </div>
                      </div>
                      <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[11px] font-semibold">
                        Answer Saved
                      </span>
                    </div>

                    {renderSampleTestCards(testEvalSummary.public_test_results || [])}

                    {(testEvalSummary.hidden_total_tests || 0) > 0 && (
                      <div className="rounded-xl bg-slate-950/70 border border-slate-800 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <span className="text-slate-300">
                          <strong>Private Evaluation Tests:</strong> {testEvalSummary.hidden_total_tests} hidden test case(s) evaluated securely on the server (inputs &amp; expected outputs remain private).
                        </span>
                        <span className="font-semibold text-indigo-300">
                          Total Server Score Basis: {testEvalSummary.passed_tests} / {testEvalSummary.total_tests} Cases Passed
                        </span>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="flex items-center justify-between pt-4 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              disabled={currentIndex === 0 || !session.allow_navigation}
              onClick={() => goToQuestion(currentIndex - 1)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium disabled:opacity-40"
            >
              <ChevronLeft className="w-4 h-4" /> Previous
            </button>
            <button
              type="button"
              disabled={currentIndex === questions.length - 1}
              onClick={() => goToQuestion(currentIndex + 1)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 text-sm font-semibold disabled:opacity-40"
            >
              Next <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </section>

        <aside className="lg:col-span-3 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 flex flex-col justify-between gap-4 h-fit lg:sticky lg:top-4">
          <div className="space-y-4">
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 text-xs space-y-1">
              <div className="font-bold text-sm">{user?.full_name}</div>
              <div className="font-mono text-slate-500">{user?.student_code}</div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold flex items-center gap-1">
                  <Camera className="w-3.5 h-3.5 text-indigo-600" /> Live Camera
                </span>
                <span className={`font-semibold ${cameraOk ? 'text-emerald-600' : 'text-rose-600'}`}>
                  {cameraOk ? 'Active (No Mic)' : 'Disconnected'}
                </span>
              </div>
              <div className="aspect-video rounded-xl bg-slate-950 overflow-hidden flex items-center justify-center">
                <video ref={videoRef} autoPlay playsInline muted className={`w-full h-full object-cover ${cameraOk ? 'block' : 'hidden'}`} />
                {!cameraOk && <VideoOff className="w-6 h-6 text-rose-400" />}
              </div>
              {cameraOk && (
                <div className="flex flex-wrap gap-1.5 text-[10px] font-semibold">
                  <span
                    className={`px-2 py-0.5 rounded-full ${
                      faceStatus === 'single_face'
                        ? 'bg-emerald-100 text-emerald-700'
                        : faceStatus === 'pending'
                        ? 'bg-slate-100 text-slate-600'
                        : 'bg-rose-100 text-rose-700'
                    }`}
                  >
                    Face: {faceStatus.replace('_', ' ')}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full ${
                      lightingStatus === 'ok'
                        ? 'bg-emerald-100 text-emerald-700'
                        : lightingStatus === 'pending'
                        ? 'bg-slate-100 text-slate-600'
                        : 'bg-amber-100 text-amber-700'
                    }`}
                  >
                    Lighting: {cameraObstructed ? 'obstructed' : lightingStatus.replace('_', ' ')}
                  </span>
                </div>
              )}
            </div>

            <div className="space-y-2 text-xs">
              <div className="flex justify-between font-medium">
                <span>Progress</span>
                <span>{answeredCount} / {questions.length} Answered</span>
              </div>
              <div className="w-full h-2 rounded-full bg-slate-100 dark:bg-slate-800">
                <div
                  className="h-full rounded-full bg-indigo-600 transition-all"
                  style={{ width: `${questions.length ? (answeredCount / questions.length) * 100 : 0}%` }}
                />
              </div>
              {warningCount > 0 && (
                <div className={`flex items-center gap-1.5 px-3 py-2 rounded-xl ${warningCount >= threshold ? 'text-rose-700 bg-rose-50 dark:bg-rose-950/60' : 'text-amber-700 bg-amber-50 dark:bg-amber-950/60'}`}>
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Integrity warnings: {warningCount} / {threshold}</span>
                </div>
              )}
              {tabSwitchCount > 0 && (
                <div className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/70 border border-rose-300 dark:border-rose-700 font-semibold">
                  <ShieldAlert className="w-4 h-4 shrink-0" />
                  <span>Tab Switches: {tabSwitchCount} / {session?.max_tab_switches || 2} (Final Warning Issued)</span>
                </div>
              )}
            </div>
          </div>

          <button
            type="button"
            disabled={submittingExam}
            onClick={() => setShowSubmitConfirm(true)}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-navy-800 hover:bg-navy-900 text-white py-3 text-sm font-semibold shadow-sm"
          >
            <Send className="w-4 h-4" /> Submit Examination
          </button>
        </aside>
      </div>

      <ConfirmDialog
        open={showSubmitConfirm}
        title="Submit Examination?"
        message={`You have answered ${answeredCount} of ${questions.length} questions. Once submitted, you cannot modify your answers.`}
        confirmLabel="Yes, Submit Final Exam"
        onConfirm={() => handleFinalSubmit(false)}
        onCancel={() => setShowSubmitConfirm(false)}
      />

      {/* Prominent Security Warning Overlay */}
      <Modal
        open={Boolean(securityAlert)}
        onClose={() => setSecurityAlert(null)}
        size="md"
        hideHeader
        closeOnBackdrop={false}
        closeOnEscape={false}
        borderClassName={
          securityAlert?.level === 3
            ? 'border-rose-500/60'
            : securityAlert?.level === 2
            ? 'border-orange-500/60'
            : 'border-amber-500/60'
        }
        bodyClassName="space-y-4 py-6"
        footer={
          <div className="flex flex-wrap gap-2 w-full justify-end">
            {securityAlert?.needsFullscreen && (
              <button
                type="button"
                onClick={() => {
                  document.documentElement.requestFullscreen?.().catch(() => {});
                  setSecurityAlert(null);
                }}
                className="rounded-xl border border-indigo-500/50 bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 text-xs font-semibold"
              >
                Re-Enter Fullscreen
              </button>
            )}
            <button
              type="button"
              onClick={() => setSecurityAlert(null)}
              className={`rounded-xl px-4 py-2 text-xs font-semibold text-white ${
                securityAlert?.level === 3
                  ? 'bg-rose-600 hover:bg-rose-700'
                  : 'bg-amber-600 hover:bg-amber-700'
              }`}
            >
              Acknowledge &amp; Return to Examination
            </button>
          </div>
        }
      >
        {securityAlert && (
          <div className="space-y-3">
            <div className="flex items-start gap-3">
              <div
                className={`w-11 h-11 rounded-2xl flex items-center justify-center shrink-0 ${
                  securityAlert.level === 3
                    ? 'bg-rose-500/15 text-rose-400'
                    : 'bg-amber-500/15 text-amber-400'
                }`}
              >
                <ShieldAlert className="w-6 h-6" />
              </div>
              <div>
                <p className="text-[11px] font-bold uppercase tracking-widest text-rose-400">
                  {securityAlert.isFinalWarning ? 'FINAL WARNING — NEXT VIOLATION ENDS EXAM' : 'SECURITY WARNING'}
                </p>
                <h2 className="text-lg font-bold text-slate-900 dark:text-white">{securityAlert.title}</h2>
              </div>
            </div>

            <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
              {securityAlert.message}
            </p>

            <div className="rounded-xl bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 p-3 text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-500 dark:text-slate-400">Monitoring Status:</span>
                <span className="font-semibold text-slate-900 dark:text-white">Your examination session is being monitored.</span>
              </div>
              {typeof securityAlert.tabSwitchCount === 'number' && (
                <div className="flex justify-between">
                  <span className="text-slate-500 dark:text-slate-400">Tab Switches Used:</span>
                  <span className="font-bold text-rose-500">
                    {securityAlert.tabSwitchCount} / {securityAlert.maxTabSwitches || 2} (Next switch ends exam!)
                  </span>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-slate-500 dark:text-slate-400">Warning Count:</span>
                <span className={`font-bold ${securityAlert.level === 3 ? 'text-rose-400' : 'text-amber-400'}`}>
                  {securityAlert.warningCount} / {securityAlert.threshold}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 dark:text-slate-400">Recorded At:</span>
                <span className="font-mono text-slate-500 dark:text-slate-300">{securityAlert.timestamp}</span>
              </div>
            </div>

            {securityAlert.level >= 3 && (
              <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3 py-2 text-xs text-rose-300 font-medium">
                Escalation Level 3: Multiple integrity alerts have occurred. This attempt has been flagged for instructor review.
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
};
