import React, { useCallback, useEffect, useState } from 'react';
import { BatchAssignButton } from './BatchAssignButton';
import { BarChart2, Database, Edit3, Layers, Plus, Trash2 } from 'lucide-react';
import { BatchAnalyticsAccessModal } from '../components/BatchAnalyticsAccessModal';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import { Batch } from '../types';

export const AdminBatchesPage: React.FC = () => {
  const { showToast } = useToast();
  const [batches, setBatches] = useState<Batch[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState<Batch | null>(null);
  const [form, setForm] = useState({ name: '', course_name: 'Python Programming', description: '', start_date: '' });
  const [deleteTarget, setDeleteTarget] = useState<Batch | null>(null);
  const [perf, setPerf] = useState<any>(null);
  const [accessBatch, setAccessBatch] = useState<Batch | null>(null);

  const loadBatches = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiRequest<Batch[]>('/admin/batches');
      setBatches(data);
    } catch (err: any) {
      showToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadBatches();
  }, [loadBatches]);

  const openCreate = () => {
    setEditing(null);
    setForm({ name: '', course_name: 'Python Programming', description: '', start_date: '' });
    setShowModal(true);
  };

  const openEdit = (b: Batch) => {
    setEditing(b);
    setForm({
      name: b.name,
      course_name: b.course_name,
      description: b.description || '',
      start_date: b.start_date || '',
    });
    setShowModal(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const payload = {
        name: form.name,
        course_name: form.course_name,
        description: form.description || null,
        start_date: form.start_date || null,
      };
      if (editing) {
        await apiRequest(`/admin/batches/${editing.id}`, { method: 'PUT', body: JSON.stringify(payload) });
        showToast('Batch updated.', 'success');
      } else {
        await apiRequest('/admin/batches', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Batch created.', 'success');
      }
      setShowModal(false);
      loadBatches();
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await apiRequest(`/admin/batches/${deleteTarget.id}`, { method: 'DELETE' });
      showToast('Batch deleted.', 'success');
      setDeleteTarget(null);
      loadBatches();
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const viewPerformance = async (b: Batch) => {
    try {
      const res = await apiRequest(`/admin/batches/${b.id}/performance`);
      setPerf(res);
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Batch Management</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Organize Python cohorts and track batch-level performance.
          </p>
        </div>
        <button
          onClick={openCreate}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 text-sm font-semibold"
        >
          <Plus className="w-4 h-4" /> New Batch
        </button>
      </div>

      {loading ? (
        <LoadingSpinner />
      ) : batches.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-12 text-center text-sm text-slate-500">
          No batches created yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {batches.map((b) => (
            <div key={b.id} className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 shadow-sm flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="p-2 rounded-xl bg-indigo-50 dark:bg-indigo-950 text-indigo-600">
                      <Layers className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="font-bold text-slate-900 dark:text-white">{b.name}</h3>
                      <p className="text-xs text-slate-500">{b.course_name}</p>
                    </div>
                  </div>
                  <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800">
                    {b.student_count} students
                  </span>
                </div>
                {b.description && <p className="mt-3 text-xs text-slate-600 dark:text-slate-400">{b.description}</p>}

                {/* Batch-wise Data Analytics Learning Access Status */}
                <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold text-slate-500">Data Analytics:</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-bold capitalize ${
                        b.analytics_enabled
                          ? 'bg-emerald-100 text-emerald-700'
                          : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400'
                      }`}
                    >
                      {b.analytics_enabled ? `Enabled • ${(b.analytics_status || 'learning').replace(/_/g, ' ')}` : 'Disabled • Not Started'}
                    </span>
                  </div>
                  {b.analytics_enabled && (b.analytics_libraries || []).length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {(b.analytics_libraries || []).map((lib) => (
                        <span key={lib} className="px-1.5 py-0.5 rounded bg-orange-50 text-orange-700 text-[10px] font-bold uppercase">
                          {lib.replace('_', ' ')}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <button
                    onClick={() => viewPerformance(b)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline"
                  >
                    <BarChart2 className="w-3.5 h-3.5" /> Performance
                  </button>
                  <button
                    type="button"
                    onClick={() => setAccessBatch(b)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-orange-600 hover:underline"
                  >
                    <Database className="w-3.5 h-3.5" /> Learning Module Access
                  </button>
                </div>
                <div className="flex gap-1">
                  <button onClick={() => openEdit(b)} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600">
                    <Edit3 className="w-4 h-4" />
                  </button>
                  <BatchAssignButton batch={b} onAssigned={loadBatches} />
                  <button onClick={() => setDeleteTarget(b)} className="p-1.5 rounded-lg hover:bg-rose-50 text-rose-600">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal
        open={showModal}
        onClose={() => setShowModal(false)}
        title={editing ? 'Edit Batch' : 'Create Batch'}
        size="md"
        onSubmit={handleSave}
        footer={
          <>
            <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-sm">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold">
              Save
            </button>
          </>
        }
      >
        <div>
          <label className="block text-xs font-medium mb-1">Batch Name *</label>
          <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium mb-1">Course Name *</label>
          <input required value={form.course_name} onChange={(e) => setForm({ ...form, course_name: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium mb-1">Start Date</label>
          <input type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium mb-1">Description</label>
          <textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm" />
        </div>
      </Modal>

      <Modal
        open={Boolean(perf)}
        onClose={() => setPerf(null)}
        title={perf ? `${perf.batch_name} — Performance` : ''}
        size="md"
        footer={
          <button type="button" onClick={() => setPerf(null)} className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold">
            Close
          </button>
        }
      >
        {perf && (
          <div className="grid grid-cols-2 gap-3 text-sm">
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800">
              <div className="text-xs text-slate-500">Students</div>
              <div className="text-xl font-bold">{perf.student_count}</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800">
              <div className="text-xs text-slate-500">Submissions</div>
              <div className="text-xl font-bold">{perf.total_submissions}</div>
            </div>
            <div className="p-3 rounded-xl bg-indigo-50 dark:bg-indigo-950">
              <div className="text-xs text-indigo-600">Average Score</div>
              <div className="text-xl font-bold">{perf.average_percentage}%</div>
            </div>
            <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-950">
              <div className="text-xs text-emerald-600">Pass Rate</div>
              <div className="text-xl font-bold">{perf.pass_rate}%</div>
            </div>
            <div className="col-span-2 p-3 rounded-xl bg-orange-50 border border-orange-200 flex items-center justify-between">
              <div>
                <div className="text-xs text-orange-700 font-medium">Code Visualizer Runs</div>
                <div className="text-lg font-bold text-neutral-900">{(perf as any).visualization_sessions ?? 0}</div>
              </div>
              <div className="text-right">
                <div className="text-xs text-neutral-500">Active Visualizer Students</div>
                <div className="text-lg font-bold text-orange-600">{(perf as any).active_visualizer_students ?? 0}</div>
              </div>
            </div>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Batch"
        message={`Delete batch "${deleteTarget?.name}"? Students will remain in the system as unassigned.`}
        confirmLabel="Delete Batch"
        danger
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />

      <BatchAnalyticsAccessModal
        batchId={accessBatch?.id || null}
        batchName={accessBatch?.name}
        onClose={() => setAccessBatch(null)}
        onSaved={loadBatches}
      />
    </div>
  );
};
