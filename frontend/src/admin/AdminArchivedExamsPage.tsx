import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Archive, FileBarChart2, RotateCcw, ShieldAlert, Trash2 } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface ArchivedExamItem {
  exam_id: string;
  exam_name: string;
  course_name: string;
  exam_date: string;
  created_at: string;
  archived_at?: string | null;
  archived_by?: string | null;
  archived_by_email?: string | null;
  assigned_students: number;
  attempted_students: number;
  completed_students: number;
  status: string;
  pre_archive_status: string;
}

export const AdminArchivedExamsPage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [items, setItems] = useState<ArchivedExamItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [actingId, setActingId] = useState<string | null>(null);

  // Strongly confirmed permanent delete modal state
  const [deleteTarget, setDeleteTarget] = useState<ArchivedExamItem | null>(null);
  const [confirmTitle, setConfirmTitle] = useState('');
  const [confirmPhrase, setConfirmPhrase] = useState('');

  const loadArchived = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiRequest<ArchivedExamItem[]>('/admin/exams/archived');
      setItems(data);
    } catch (err: any) {
      showToast(err.message || 'Failed to load archived examinations', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadArchived();
  }, [loadArchived]);

  const handleRestore = async (item: ArchivedExamItem) => {
    setActingId(item.exam_id);
    try {
      const res = await apiRequest<{ restored_status: string }>(`/admin/exams/${item.exam_id}/restore`, {
        method: 'POST',
      });
      showToast(
        `Exam "${item.exam_name}" restored (status: ${res.restored_status}). Existing student assignments & rules preserved.`,
        'success',
      );
      loadArchived();
    } catch (err: any) {
      showToast(err.message || 'Failed to restore exam', 'error');
    } finally {
      setActingId(null);
    }
  };

  const handlePermanentDelete = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!deleteTarget) return;
    setActingId(deleteTarget.exam_id);
    try {
      await apiRequest(`/admin/exams/${deleteTarget.exam_id}/permanent`, {
        method: 'DELETE',
        body: JSON.stringify({
          confirm_title: confirmTitle,
          confirm_phrase: confirmPhrase,
        }),
      });
      showToast(`Permanently deleted "${deleteTarget.exam_name}".`, 'success');
      setDeleteTarget(null);
      setConfirmTitle('');
      setConfirmPhrase('');
      loadArchived();
    } catch (err: any) {
      showToast(err.message || 'Permanent deletion failed', 'error');
    } finally {
      setActingId(null);
    }
  };

  if (loading) return <LoadingSpinner label="Loading archived examinations..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Archive className="w-6 h-6 text-indigo-600" /> Archived Examinations
          </h1>
          <p className="text-sm text-slate-500">
            Archived exams are hidden from student dashboards while retaining all historical attempts, codes, marks, and proctoring logs.
          </p>
        </div>
        <button
          onClick={() => navigate('/admin/exams')}
          className="rounded-xl border border-slate-200 dark:border-slate-700 px-3.5 py-2 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          Back to Active Examinations
        </button>
      </div>

      <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 dark:bg-slate-800/70 text-left text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Exam Name &amp; ID</th>
              <th className="px-4 py-3">Created Date</th>
              <th className="px-4 py-3">Archived Date &amp; By</th>
              <th className="px-4 py-3">Assigned</th>
              <th className="px-4 py-3">Attempted</th>
              <th className="px-4 py-3">Completed</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {items.map((item) => (
              <tr key={item.exam_id} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40">
                <td className="px-4 py-3">
                  <div className="font-semibold text-slate-900 dark:text-white">{item.exam_name}</div>
                  <div className="text-[11px] font-mono text-slate-400">
                    {item.exam_id.slice(0, 8)} • {item.course_name}
                  </div>
                </td>
                <td className="px-4 py-3 text-xs">{new Date(item.created_at).toLocaleDateString()}</td>
                <td className="px-4 py-3 text-xs">
                  <div>{item.archived_at ? new Date(item.archived_at).toLocaleString() : '—'}</div>
                  <div className="text-[11px] text-slate-400">{item.archived_by_email || 'Admin'}</div>
                </td>
                <td className="px-4 py-3 text-xs font-semibold">{item.assigned_students}</td>
                <td className="px-4 py-3 text-xs font-semibold">{item.attempted_students}</td>
                <td className="px-4 py-3 text-xs font-semibold">{item.completed_students}</td>
                <td className="px-4 py-3">
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-200 text-slate-700 capitalize">
                    {item.status} (was {item.pre_archive_status})
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="inline-flex flex-wrap justify-end gap-1.5">
                    <button
                      onClick={() => navigate(`/admin/reports?examId=${item.exam_id}`)}
                      className="rounded-lg border border-indigo-200 text-indigo-700 bg-indigo-50/70 hover:bg-indigo-100 px-2.5 py-1 text-xs font-semibold"
                    >
                      <FileBarChart2 className="w-3.5 h-3.5 inline mr-1" /> Reports &amp; Attempts
                    </button>
                    <button
                      disabled={actingId === item.exam_id}
                      onClick={() => handleRestore(item)}
                      className="rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white px-2.5 py-1 text-xs font-semibold"
                    >
                      <RotateCcw className="w-3.5 h-3.5 inline mr-1" /> Restore
                    </button>
                    <button
                      disabled={actingId === item.exam_id}
                      onClick={() => {
                        setDeleteTarget(item);
                        setConfirmTitle('');
                        setConfirmPhrase('');
                      }}
                      className="rounded-lg bg-rose-600 hover:bg-rose-700 disabled:opacity-40 text-white px-2.5 py-1 text-xs font-semibold"
                    >
                      <Trash2 className="w-3.5 h-3.5 inline mr-1" /> Delete Permanently
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-slate-400">
                  No archived examinations found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Strong Two-Factor Confirmation Dialog for Permanent Delete */}
      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Permanently Delete Examination?"
        size="lg"
        borderClassName="border-rose-300 dark:border-rose-800"
        busy={Boolean(deleteTarget && actingId === deleteTarget.exam_id)}
        onSubmit={handlePermanentDelete}
        footer={
          deleteTarget ? (
            <>
              <button
                type="button"
                disabled={actingId === deleteTarget.exam_id}
                onClick={() => setDeleteTarget(null)}
                className="rounded-xl border border-slate-200 dark:border-slate-700 px-4 py-2 text-sm font-medium"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={
                  actingId === deleteTarget.exam_id ||
                  confirmTitle.trim() !== deleteTarget.exam_name.trim() ||
                  confirmPhrase.trim() !== 'DELETE PERMANENTLY'
                }
                className="rounded-xl bg-rose-600 hover:bg-rose-700 disabled:opacity-40 text-white px-4 py-2 text-sm font-semibold"
              >
                {actingId === deleteTarget.exam_id ? 'Deleting...' : 'Confirm Permanent Delete'}
              </button>
            </>
          ) : null
        }
      >
        {deleteTarget && (
          <>
            <div className="flex items-start gap-3">
              <div className="p-2.5 rounded-xl bg-rose-100 text-rose-700 shrink-0">
                <ShieldAlert className="w-6 h-6" />
              </div>
              <p className="text-xs text-slate-500 leading-relaxed">
                This irreversible action permanently removes <strong>{deleteTarget.exam_name}</strong> along with all student attempts, answers, access codes, reports, and proctoring logs. An audit log entry will be recorded.
              </p>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="font-semibold block mb-1">
                  Type exact exam title (<span className="font-mono text-rose-600">{deleteTarget.exam_name}</span>):
                </label>
                <input
                  required
                  value={confirmTitle}
                  onChange={(e) => setConfirmTitle(e.target.value)}
                  placeholder={deleteTarget.exam_name}
                  className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="font-semibold block mb-1">
                  Type <span className="font-mono text-rose-600">DELETE PERMANENTLY</span> to confirm:
                </label>
                <input
                  required
                  value={confirmPhrase}
                  onChange={(e) => setConfirmPhrase(e.target.value)}
                  placeholder="DELETE PERMANENTLY"
                  className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 font-mono text-sm"
                />
              </div>
            </div>
          </>
        )}
      </Modal>
    </div>
  );
};
