import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { AlertTriangle, Camera, CheckCircle2, KeyRound, RefreshCw, ShieldAlert, Sparkles, VideoOff } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import { analyzeVideoFrame, FrameProctoringResult } from '../utils/proctoring';

export const StudentExamPrecheckPage: React.FC = () => {
  const { examId } = useParams<{ examId: string }>();
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [info, setInfo] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [accessCode, setAccessCode] = useState('');
  const [consentChecked, setConsentChecked] = useState(false);
  const [cameraReady, setCameraReady] = useState(false);
  const [lightingBlockedNotice, setLightingBlockedNotice] = useState(false);
  const [softBackdrop, setSoftBackdrop] = useState(false);
  const [cameraStatus, setCameraStatus] = useState<'idle' | 'requesting' | 'granted' | 'denied'>('idle');
  const [frameCheck, setFrameCheck] = useState<FrameProctoringResult | null>(null);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  useEffect(() => {
    apiRequest(`/student/exams/${examId}/instructions`)
      .then(setInfo)
      .catch((err) => showToast(err.message, 'error'))
      .finally(() => setLoading(false));

    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, [examId, showToast]);

  useEffect(() => {
    if (!cameraReady) return;
    let active = true;
    const runAnalysis = async () => {
      const res = await analyzeVideoFrame(videoRef.current);
      if (active && res.frameReady) {
        setFrameCheck(res);
      }
    };
    const timer = window.setInterval(runAnalysis, 1200);
    runAnalysis();
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [cameraReady]);

  const requireCamera = info ? info.require_camera_proctoring !== false : true;
  const requireMicrophone = Boolean(info?.require_microphone);
  void lightingBlockedNotice;

  const requestCameraPreview = async () => {
    if (!requireCamera) return;
    setCameraStatus('requesting');
    try {
      // Request video (and audio ONLY when administrator explicitly requires microphone on this exam)
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: requireMicrophone });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setCameraReady(true);
      setCameraStatus('granted');
      showToast(
        requireMicrophone
          ? 'Camera & microphone preview active.'
          : 'Camera preview active (microphone not requested).',
        'success',
      );
    } catch {
      setCameraReady(false);
      setLightingBlockedNotice(false);
      setCameraStatus('denied');
      setFrameCheck(null);
      showToast(
        requireMicrophone
          ? 'Camera and microphone permissions are required to start this examination.'
          : 'Camera permission is required to start this examination.',
        'error',
      );
    }
  };

  const lightingBlocked = Boolean(
    requireCamera &&
      frameCheck?.frameReady &&
      (frameCheck.obstructed || frameCheck.lightingStatus === 'dark' || frameCheck.faceStatus === 'multiple_faces'),
  );

  const triggerStart = async () => {
    if (requireCamera && !cameraReady) {
      showToast('Please enable webcam preview before starting.', 'error');
      return;
    }
    if (lightingBlocked) {
      showToast(frameCheck?.message || 'Camera lighting or visibility check did not pass.', 'error');
      return;
    }
    if (!consentChecked) {
      showToast('Please acknowledge the proctoring & privacy consent checkbox.', 'error');
      return;
    }
    setStarting(true);
    setStartError(null);
    if (info?.require_fullscreen !== false) {
      try {
        await document.documentElement.requestFullscreen?.();
      } catch {
        // Automated or restricted browsers still allow entering room with fullscreen reminder banner
      }
    }
    try {
      const res = await apiRequest<{ attempt_id: string; session_token?: string }>(
        `/student/exams/${examId}/start`,
        {
          method: 'POST',
          body: JSON.stringify({
            access_code: accessCode.trim().toUpperCase(),
            camera_consent_given: true,
          }),
        },
      );
      if (res.session_token) {
        sessionStorage.setItem(`bit_exam_session_${res.attempt_id}`, res.session_token);
      }
      streamRef.current?.getTracks().forEach((t) => t.stop());
      navigate(`/student/attempts/${res.attempt_id}`, { replace: true });
    } catch (err: any) {
      const msg = err.message || 'Could not prepare your personalized examination.';
      setStartError(msg);
      showToast(msg, 'error');
    } finally {
      setStarting(false);
    }
  };

  const handleStartExam = async (e: React.FormEvent) => {
    e.preventDefault();
    await triggerStart();
  };

  if (loading) return <LoadingSpinner label="Loading examination instructions..." />;
  if (!info) return null;

  return (
    <div className="max-w-4xl mx-auto space-y-6 relative">
      {/* Pre-Generated Paper Loading Overlay */}
      <Modal
        open={starting}
        size="md"
        hideHeader
        closeOnBackdrop={false}
        closeOnEscape={false}
        borderClassName="border-indigo-500/30"
        bodyClassName="text-center space-y-4 py-8"
      >
        <div className="w-14 h-14 mx-auto rounded-2xl bg-indigo-50 dark:bg-indigo-950 text-indigo-600 flex items-center justify-center animate-pulse">
          <Sparkles className="w-7 h-7" />
        </div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-white">
          Starting Your Examination Session
        </h2>
        <p className="text-xs text-slate-500 leading-relaxed">
          Validating your access code and loading your pre-generated question paper. Your timer begins only once your session opens.
        </p>
        <div className="w-full h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
          <div className="h-full w-2/3 rounded-full bg-indigo-600 animate-pulse" />
        </div>
      </Modal>

      <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm space-y-4">
        <div className="flex flex-wrap justify-between gap-2">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">{info.title}</h1>
            <p className="text-sm text-slate-500">
              {info.course_name} • {info.exam_date} • {info.duration_minutes} Minutes • {info.total_marks} Marks
              {info.total_questions ? ` • ${info.total_questions} Questions` : ''}
              {info.end_time ? ` • Hard Close: ${String(info.end_time).slice(0, 5)} IST (auto-submits when window closes)` : ''}
            </p>
          </div>
          <span className="px-3 py-1 h-fit rounded-full bg-indigo-100 text-indigo-700 text-xs font-semibold uppercase">
            {info.status}
          </span>
        </div>

        <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4 text-sm space-y-2">
          <h2 className="font-semibold">Examination Instructions</h2>
          <p className="whitespace-pre-line text-slate-600 dark:text-slate-300 text-xs leading-relaxed">
            {info.instructions || 'Read every question carefully. Keep your camera active throughout the exam.'}
          </p>
        </div>

        <div className="rounded-xl border border-indigo-200 dark:border-indigo-800 bg-indigo-50/70 dark:bg-indigo-950/40 p-4 flex items-start gap-3 text-xs text-indigo-900 dark:text-indigo-200">
          <ShieldAlert className="w-5 h-5 text-indigo-600 shrink-0 mt-0.5" />
          <div>
            <strong className="block mb-0.5">Proctoring &amp; Privacy Disclosure</strong>
            {!requireCamera ? (
              'Standard Examination Mode: Webcam proctoring is disabled for your session. Browser integrity rules (fullscreen & tab focus) still apply.'
            ) : (
              info.camera_privacy_notice ||
              (requireMicrophone
                ? 'Webcam video and microphone checks are enabled for this examination alongside browser integrity monitoring.'
                : 'Webcam video preview (without audio/microphone) is used locally during the exam alongside browser integrity monitoring.')
            )}
            {info.capture_evidence && (
              <span className="block mt-1 font-medium">
                Note: Periodic anomaly snapshots are enabled by your administrator and stored securely for review.
              </span>
            )}
            {info.monitor_tab_switch !== false && (
              <span className="block mt-1.5 font-semibold text-rose-700 dark:text-rose-300">
                Strict Tab-Switch Rule: Your 1st tab switch issues a FINAL WARNING. Switching tabs {info.max_tab_switches || 2} times will immediately end and auto-submit your exam.
              </span>
            )}
          </div>
        </div>
      </div>

      {startError && (
        <div className="rounded-2xl border border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-950/50 p-4 flex flex-wrap items-center justify-between gap-3 text-xs text-rose-800 dark:text-rose-200">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
            <div>
              <p className="font-bold">Could not prepare examination paper</p>
              <p>{startError}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={triggerStart}
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white px-3.5 py-2 font-semibold"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Retry
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {!requireCamera ? (
          <div className="rounded-2xl bg-white dark:bg-slate-900 border border-emerald-200 dark:border-emerald-900/60 p-5 shadow-sm flex flex-col justify-between space-y-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-sm flex items-center gap-2">
                  <VideoOff className="w-4 h-4 text-emerald-600" /> Standard Examination (Camera Disabled)
                </h2>
                <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-700">
                  Camera Not Required
                </span>
              </div>
              <div className="rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-900 p-4 text-xs text-emerald-900 dark:text-emerald-200 space-y-2 leading-relaxed">
                <p className="font-semibold">Your administrator has configured this session without webcam proctoring.</p>
                <p>
                  No camera or microphone permissions will be requested before or during this exam. Focus on the instructions and enter your access code on the right to begin.
                </p>
              </div>
            </div>
            <div className="text-[11px] text-slate-500">
              Fullscreen and tab-switch rules configured by the instructor remain active.
            </div>
          </div>
        ) : (
          <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-sm flex items-center gap-2">
                <Camera className="w-4 h-4 text-indigo-600" />{' '}
                {requireMicrophone ? 'Webcam & Microphone Check' : 'Webcam Check (Video Only)'}
              </h2>
              <span
                className={`text-xs font-semibold px-2.5 py-0.5 rounded-full ${
                  cameraStatus === 'granted'
                    ? 'bg-emerald-100 text-emerald-700'
                    : cameraStatus === 'denied'
                    ? 'bg-rose-100 text-rose-700'
                    : 'bg-slate-100 text-slate-600'
                }`}
              >
                {cameraStatus === 'granted'
                  ? 'Camera Active'
                  : cameraStatus === 'denied'
                  ? 'Permission Denied'
                  : 'Not Connected'}
              </span>
            </div>

            <div className="aspect-video rounded-xl bg-slate-950 overflow-hidden flex items-center justify-center relative">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                style={
                  frameCheck?.framingTransform
                    ? {
                        transform: `scale(${frameCheck.framingTransform.scale}) translate(${frameCheck.framingTransform.translateXPercent}%, ${frameCheck.framingTransform.translateYPercent}%)`,
                      }
                    : undefined
                }
                className={`w-full h-full object-cover transition-transform duration-500 ease-out ${cameraReady ? 'block' : 'hidden'}`}
              />
              {cameraReady && softBackdrop && (
                <div
                  className="pointer-events-none absolute inset-0"
                  style={{
                    background:
                      'radial-gradient(ellipse 36% 48% at 50% 44%, transparent 56%, rgba(15, 23, 42, 0.72) 100%)',
                    backdropFilter: 'blur(3px)',
                  }}
                />
              )}
              {cameraReady && (
                <div className="pointer-events-none absolute bottom-2 left-2 right-2 flex items-center justify-between text-[10px] font-semibold">
                  <span className="px-2 py-0.5 rounded bg-black/60 text-white">
                    {frameCheck?.faceStatus === 'single_face' ? 'Head & Shoulders Centered' : 'Center Yourself in View'}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSoftBackdrop((v) => !v)}
                    className="pointer-events-auto px-2 py-0.5 rounded bg-black/65 hover:bg-black/80 text-white border border-white/20"
                  >
                    {softBackdrop ? 'Normal Preview' : 'Soft Background'}
                  </button>
                </div>
              )}
              {!cameraReady && (
                <div className="text-center text-slate-400 text-xs space-y-2 p-4">
                  <VideoOff className="w-8 h-8 mx-auto opacity-60" />
                  <p>
                    {cameraStatus === 'denied'
                      ? 'Camera permission was blocked. Click the lock/camera icon in your browser address bar, allow access, and retry.'
                      : 'Click "Enable Camera Preview" below to verify webcam access.'}
                  </p>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={requestCameraPreview}
              className="w-full rounded-xl border border-indigo-600 text-indigo-600 hover:bg-indigo-50 dark:hover:bg-indigo-950 py-2 text-sm font-semibold transition"
            >
              {cameraReady ? 'Re-check Camera' : 'Enable Camera Preview'}
            </button>

            {frameCheck?.frameReady && (
              <div
                className={`rounded-xl p-3 text-xs space-y-1.5 border ${
                  lightingBlocked
                    ? 'bg-rose-50 dark:bg-rose-950/40 border-rose-200 dark:border-rose-900 text-rose-700 dark:text-rose-200'
                    : frameCheck.lightingStatus === 'low_light' || frameCheck.lightingStatus === 'overexposed' || frameCheck.faceStatus === 'no_face'
                    ? 'bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-900 text-amber-800 dark:text-amber-200'
                    : 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-900 text-emerald-700 dark:text-emerald-200'
                }`}
              >
                <div className="flex flex-wrap gap-2 font-semibold">
                  <span>Lighting: {frameCheck.lightingStatus.replace('_', ' ')}</span>
                  <span>•</span>
                  <span>Face: {frameCheck.faceStatus.replace('_', ' ')}</span>
                </div>
                <p>{frameCheck.message}</p>
              </div>
            )}
          </div>
        )}

        <form
          onSubmit={handleStartExam}
          className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 shadow-sm flex flex-col justify-between space-y-4"
        >
          <div className="space-y-4">
            <h2 className="font-semibold text-sm flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-indigo-600" /> Enter Unique Access Code
            </h2>
            <p className="text-xs text-slate-500">
              Enter the single-use access code provided by your administrator or proctor.
            </p>
            <input
              type="text"
              required
              value={accessCode}
              onChange={(e) => setAccessCode(e.target.value)}
              placeholder="e.g. BIT-ABCD-1234"
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-4 py-3 text-center font-mono text-lg tracking-widest uppercase outline-none focus:border-indigo-500"
            />

            <label className="flex items-start gap-2.5 text-xs text-slate-600 dark:text-slate-300 cursor-pointer pt-2">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => setConsentChecked(e.target.checked)}
                className="mt-0.5"
              />
              <span>
                {!requireCamera
                  ? 'I acknowledge the examination rules and browser integrity monitoring for this session.'
                  : requireMicrophone
                  ? 'I consent to live webcam and microphone monitoring and browser integrity monitoring during this examination.'
                  : 'I consent to live webcam preview (no video recording, no microphone audio) and browser integrity monitoring during this examination.'}
              </span>
            </label>
          </div>

          <button
            type="submit"
            disabled={starting || (requireCamera && !cameraReady) || !consentChecked || lightingBlocked}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white py-3 text-sm font-semibold shadow-sm transition"
          >
            <CheckCircle2 className="w-4 h-4" />
            {starting ? 'Preparing Exam...' : info.has_active_attempt ? 'Resume Examination' : 'Start Examination Now'}
          </button>
        </form>
      </div>
    </div>
  );
};
