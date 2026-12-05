import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Camera,
  Clock,
  Download,
  Eye,
  FileBarChart2,
  FileSpreadsheet,
  FileText,
  ShieldAlert,
  Trash2,
} from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest, downloadFileWithAuth } from '../services/api';
import { Exam } from '../types';

function sanitizeFilename(name: string): string {
  return (name || 'Report').trim().replace(/[^A-Za-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 60) || 'Report';
}

export const AdminExamReportsPage: React.FC = () => {
  const { showToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [exams, setExams] = useState<Exam[]>([]);
  const [selectedExamId, setSelectedExamId] = useState<string>(searchParams.get('examId') || '');
  const [report, setReport] = useState<any>(null);
  const [loadingExams, setLoadingExams] = useState(true);
  const [loadingReport, setLoadingReport] = useState(false);

  // Selected student inspection drawer/modal
  const [activeStudent, setActiveStudent] = useState<any>(null);
  const [evidenceList, setEvidenceList] = useState<any[]>([]);
  const [loadingEvidence, setLoadingEvidence] = useState(false);

  const loadExams = useCallback(async () => {
    setLoadingExams(true);
    try {
      const data = await apiRequest<Exam[]>('/admin/exams?include_archived=true');
      setExams(data);
      if (!selectedExamId && data.length > 0) {
        setSelectedExamId(data[0].id);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load exams', 'error');
    } finally {
      setLoadingExams(false);
    }
  }, [selectedExamId, showToast]);

  const loadReport = useCallback(
    async (eid: string) => {
      if (!eid) return;
      setLoadingReport(true);
      try {
        const data = await apiRequest<any>(`/admin/exams/${eid}/reports`);
        setReport(data);
      } catch (err: any) {
        showToast(err.message || 'Failed to generate examination report', 'error');
      } finally {
        setLoadingReport(false);
      }
    },
    [showToast],
  );

  useEffect(() => {
    loadExams();
  }, [loadExams]);

  useEffect(() => {
    if (selectedExamId) {
      loadReport(selectedExamId);
    }
  }, [loadReport, selectedExamId]);

  const handleSelectExam = (eid: string) => {
    setSelectedExamId(eid);
    setSearchParams(eid ? { examId: eid } : {});
  };

  const openEvidence = async (stu: any) => {
    setActiveStudent(stu);
    setEvidenceList([]);
    if (!stu.attempt_id || !selectedExamId) return;
    setLoadingEvidence(true);
    try {
      const evs = await apiRequest<any[]>(
        `/admin/exams/${selectedExamId}/attempts/${stu.attempt_id}/evidence`,
      );
      setEvidenceList(evs);
    } catch (err: any) {
      showToast(err.message || 'Could not load proctoring evidence', 'error');
    } finally {
      setLoadingEvidence(false);
    }
  };

  const handlePurgeExpiredEvidence = async () => {
    if (!selectedExamId) return;
    try {
      const res = await apiRequest<{ deleted_count: number }>(
        `/admin/exams/${selectedExamId}/evidence/purge`,
        { method: 'DELETE' },
      );
      showToast(`Purged ${res.deleted_count} expired evidence snapshot(s).`, 'success');
      loadReport(selectedExamId);
    } catch (err: any) {
      showToast(err.message || 'Purge failed', 'error');
    }
  };

  const riskBadgeClass = (level: string) => {
    if (level === 'High Risk') return 'bg-rose-100 text-rose-700 border border-rose-200';
    if (level === 'Medium Risk') return 'bg-amber-100 text-amber-800 border border-amber-200';
    return 'bg-emerald-100 text-emerald-700 border border-emerald-200';
  };

  if (loadingExams) return <LoadingSpinner label="Loading examinations for reporting..." />;

  const ov = report?.overall;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <FileBarChart2 className="w-6 h-6 text-indigo-600" /> Examination &amp; AI Proctoring Reports
          </h1>
          <p className="text-sm text-slate-500">
            Overall performance metrics, individual student outcomes, chronological proctoring timelines, and branded exports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select Examination"
            value={selectedExamId}
            onChange={(e) => handleSelectExam(e.target.value)}
            className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm min-w-[240px]"
          >
            {exams.map((ex) => (
              <option key={ex.id} value={ex.id}>
                {ex.title} ({ex.is_archived ? 'Archived' : ex.status})
              </option>
            ))}
          </select>

          {report && (
            <>
              <button
                onClick={() =>
                  downloadFileWithAuth(
                    `/admin/exams/${selectedExamId}/reports/excel`,
                    `BrightInfoTech_${sanitizeFilename(report.exam_name)}_Report.xlsx`,
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white px-3.5 py-2 text-xs font-semibold"
              >
                <FileSpreadsheet className="w-4 h-4" /> Download Excel Report
              </button>
              <button
                onClick={() =>
                  downloadFileWithAuth(
                    `/admin/exams/${selectedExamId}/reports/pdf`,
                    `BrightInfoTech_${sanitizeFilename(report.exam_name)}_Summary_Report.pdf`,
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-3.5 py-2 text-xs font-semibold"
              >
                <FileText className="w-4 h-4" /> Download PDF Report
              </button>
              <button
                onClick={handlePurgeExpiredEvidence}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-2 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
                title="Purge snapshots past retention window"
              >
                <Trash2 className="w-3.5 h-3.5" /> Purge Expired Evidence
              </button>
            </>
          )}
        </div>
      </div>

      {loadingReport && <LoadingSpinner label="Building examination & proctoring report..." />}

      {!loadingReport && report && ov && (
        <>
          {/* Overall Examination KPI Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
              <div className="text-xs text-slate-500">Assigned / Started</div>
              <div className="text-2xl font-bold mt-1">
                {ov.total_assigned} <span className="text-sm font-normal text-slate-400">/ {ov.total_started}</span>
              </div>
            </div>
            <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
              <div className="text-xs text-slate-500">Completed / Missed</div>
              <div className="text-2xl font-bold mt-1 text-emerald-600">
                {ov.total_completed} <span className="text-sm font-normal text-rose-500">/ {ov.not_attempted}</span>
              </div>
            </div>
            <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
              <div className="text-xs text-slate-500">Average Score</div>
              <div className="text-2xl font-bold mt-1 text-indigo-600">{ov.average_score_percentage}%</div>
              <div className="text-[11px] text-slate-400">
                High {ov.highest_score_percentage}% • Low {ov.lowest_score_percentage}%
              </div>
            </div>
            <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
              <div className="text-xs text-slate-500">Completion Rate</div>
              <div className="text-2xl font-bold mt-1">{ov.completion_percentage}%</div>
              <div className="text-[11px] text-slate-400">Disqualified: {ov.disqualified}</div>
            </div>
            <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4">
              <div className="text-xs text-slate-500">Avg Completion Time</div>
              <div className="text-2xl font-bold mt-1">
                {(ov.average_completion_seconds / 60).toFixed(1)} <span className="text-sm font-normal">mins</span>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50/70 dark:bg-amber-950/30 p-3 text-xs text-amber-900 dark:text-amber-200 flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0" />
            <span>
              <strong>Advisory Note:</strong> AI Proctoring Risk Score &amp; Level are supportive review indicators only. False positives (lighting shifts, browser quirks) can occur — human administrator review is required before making disciplinary decisions.
            </span>
          </div>

          {/* Individual Student Performance & AI Proctoring Table */}
          <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto shadow-sm">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/70 text-left text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Student &amp; Attempt ID</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Questions (Att / Right / Wrong)</th>
                  <th className="px-4 py-3">Score &amp; %</th>
                  <th className="px-4 py-3">Time</th>
                  <th className="px-4 py-3">Warnings &amp; Camera</th>
                  <th className="px-4 py-3">AI Risk Indicator</th>
                  <th className="px-4 py-3 text-right">Details &amp; PDF</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(report.students || []).map((stu: any) => (
                  <tr key={stu.student_id} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900 dark:text-white">{stu.student_name}</div>
                      <div className="text-xs text-slate-400">
                        {stu.registration_id} • {stu.batch}
                      </div>
                      {stu.attempt_id && (
                        <div className="text-[10px] font-mono text-slate-400 mt-0.5">
                          Attempt: {stu.attempt_id.slice(0, 8)}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <span className="capitalize font-medium">{stu.attempt_status.replace('_', ' ')}</span>
                      {stu.flagged_for_review && (
                        <div className="mt-1">
                          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-100 text-rose-700 border border-rose-200">
                            Flagged for Review
                          </span>
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {stu.questions_attempted}/{stu.total_questions} attempted •{' '}
                      <span className="text-emerald-600 font-semibold">{stu.correct_answers}✓</span> /{' '}
                      <span className="text-rose-600 font-semibold">{stu.incorrect_answers}✕</span>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-bold">
                        {stu.marks_obtained} / {stu.total_marks} ({stu.percentage}%)
                      </div>
                      <div className={stu.passed ? 'text-emerald-600 font-semibold' : 'text-rose-600 font-semibold'}>
                        {stu.attempt_status === 'not_attempted' ? '—' : stu.passed ? 'PASSED' : 'FAILED'}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <Clock className="w-3.5 h-3.5 inline mr-1 text-slate-400" />
                      {Math.round((stu.time_taken_seconds || 0) / 60)}m
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-semibold">
                        Warnings: {stu.warning_count ?? stu.proctoring?.warning_count ?? 0}
                        {stu.proctoring?.warning_threshold ? ` / ${stu.proctoring.warning_threshold}` : ''}
                      </div>
                      <div className="text-[11px] text-slate-400 capitalize">
                        Cam: {(stu.proctoring?.camera_status || stu.proctoring?.camera_monitoring_status || 'inactive').replace('_', ' ')}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <span className={`px-2.5 py-0.5 rounded-full font-semibold ${riskBadgeClass(stu.proctoring.risk_level)}`}>
                        {stu.proctoring.risk_level} ({stu.proctoring.risk_score}/100)
                      </span>
                      <div className="text-[11px] text-slate-400 mt-0.5">
                        {stu.proctoring.total_suspicious_events} events • {stu.proctoring.evidence_count || 0} snapshots
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex flex-wrap justify-end gap-1.5">
                        <button
                          onClick={() => openEvidence(stu)}
                          className="rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          <Eye className="w-3.5 h-3.5 inline mr-1" /> Timeline
                        </button>
                        <button
                          onClick={() =>
                            downloadFileWithAuth(
                              `/admin/exams/${selectedExamId}/students/${stu.student_id}/report-pdf`,
                              `BrightInfoTech_${sanitizeFilename(stu.registration_id || stu.student_name)}_Report.pdf`,
                            )
                          }
                          className="rounded-lg bg-indigo-50 text-indigo-700 hover:bg-indigo-100 px-2.5 py-1 text-xs font-semibold"
                        >
                          <Download className="w-3.5 h-3.5 inline mr-1" /> Student PDF
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {(!report.students || report.students.length === 0) && (
                  <tr>
                    <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                      No students assigned to this examination.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      {/* Chronological Proctoring Timeline & Evidence Modal */}
      <Modal
        open={Boolean(activeStudent)}
        onClose={() => setActiveStudent(null)}
        title={
          activeStudent
            ? `AI Proctoring Detail — ${activeStudent.student_name} (${activeStudent.registration_id})`
            : ''
        }
        subtitle={
          activeStudent
            ? `Exam: ${activeStudent.exam_name || report?.exam_name} • Attempt ID: ${activeStudent.attempt_id || 'Not Started'} • Camera: ${activeStudent.proctoring.camera_permission_status} (${activeStudent.proctoring.camera_monitoring_status})`
            : undefined
        }
        size="4xl"
        bodyClassName="space-y-5"
        footer={
          <button
            type="button"
            onClick={() => setActiveStudent(null)}
            className="rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium"
          >
            Close
          </button>
        }
      >
        {activeStudent && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
              <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800">
                <div className="text-slate-500">Warnings &amp; Review</div>
                <div className="font-bold text-base">
                  {activeStudent.warning_count ?? activeStudent.proctoring.warning_count ?? 0} / {activeStudent.proctoring.warning_threshold || 5}
                </div>
                {activeStudent.flagged_for_review && (
                  <span className="inline-block mt-0.5 px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 text-[10px] font-bold">
                    Flagged for Review
                  </span>
                )}
              </div>
              <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800">
                <div className="text-slate-500">Risk Score</div>
                <div className="font-bold text-base">
                  {activeStudent.proctoring.risk_score}/100 ({activeStudent.proctoring.risk_level})
                </div>
              </div>
              <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800">
                <div className="text-slate-500">No Face / Multi-Face</div>
                <div className="font-bold text-base">
                  {activeStudent.proctoring.no_face_events} / {activeStudent.proctoring.multiple_face_events}
                </div>
              </div>
              <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800">
                <div className="text-slate-500">Tab Switch / Fullscreen Exit</div>
                <div className="font-bold text-base">
                  {activeStudent.proctoring.tab_switch_events} / {activeStudent.proctoring.fullscreen_exit_events}
                </div>
              </div>
              <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800">
                <div className="text-slate-500">Cam Drops / Clipboard</div>
                <div className="font-bold text-base">
                  {activeStudent.proctoring.camera_interruption_events} / {activeStudent.proctoring.clipboard_nav_events}
                </div>
              </div>
            </div>

            {/* Chronological Event Timeline */}
            <div className="space-y-2">
              <h3 className="text-sm font-bold">Chronological Event Timeline</h3>
              <div className="border border-slate-200 dark:border-slate-800 rounded-xl divide-y divide-slate-100 dark:divide-slate-800 text-xs">
                {(activeStudent.proctoring.timeline || []).map((ev: any, idx: number) => (
                  <div key={idx} className="px-3 py-2 flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <span className="font-semibold text-slate-800 dark:text-slate-200">{ev.label}</span>
                      <span className="ml-2 font-mono text-[11px] text-slate-400">({ev.event_type})</span>
                      {ev.duration_seconds > 0 && (
                        <span className="ml-2 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold">
                          {ev.duration_seconds}s
                        </span>
                      )}
                    </div>
                    <span className="text-slate-400 shrink-0">
                      {ev.timestamp || ev.occurred_at ? new Date(ev.timestamp || ev.occurred_at).toLocaleString() : ev.time_display || '—'}
                    </span>
                  </div>
                ))}
                {(activeStudent.proctoring.timeline || []).length === 0 && (
                  <div className="p-4 text-center text-slate-400">No monitoring events recorded.</div>
                )}
              </div>
            </div>

            {/* Optional Consented Evidence Snapshots */}
            <div className="space-y-2">
              <h3 className="text-sm font-bold flex items-center gap-1.5">
                <Camera className="w-4 h-4 text-indigo-600" /> Captured Anomaly Evidence
              </h3>
              {loadingEvidence ? (
                <p className="text-xs text-slate-400">Loading captured snapshots...</p>
              ) : evidenceList.length === 0 ? (
                <p className="text-xs text-slate-400">
                  No snapshots captured (evidence capture is disabled or no triggers fired).
                </p>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {evidenceList.map((ev) => (
                    <div key={ev.id} className="rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden text-[11px]">
                      <img src={ev.image_data_url} alt={ev.event_type} className="w-full h-28 object-cover bg-slate-950" />
                      <div className="p-2">
                        <div className="font-semibold">{ev.event_type}</div>
                        <div className="text-slate-400">{new Date(ev.captured_at).toLocaleTimeString()}</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </Modal>
    </div>
  );
};
