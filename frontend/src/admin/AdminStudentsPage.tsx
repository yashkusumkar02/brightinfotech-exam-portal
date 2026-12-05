import React, { useCallback, useEffect, useState } from 'react';
import {
  Copy,
  History,
  KeyRound,
  Plus,
  Search,
  Trash2,
  Upload,
  UserCheck,
  UserMinus,
  Edit3,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import { Batch, Student } from '../types';

export const AdminStudentsPage: React.FC = () => {
  const { showToast } = useToast();
  const [students, setStudents] = useState<Student[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [batchFilter, setBatchFilter] = useState('');

  // Modal states
  const [showFormModal, setShowFormModal] = useState(false);
  const [editingStudent, setEditingStudent] = useState<Student | null>(null);
  const [formData, setFormData] = useState({
    full_name: '',
    username: '',
    email: '',
    phone: '',
    password: '',
    batch_ids: [] as string[],
  });
  const [createdCredentials, setCreatedCredentials] = useState<{ username: string; password: string } | null>(null);

  const [showCsvModal, setShowCsvModal] = useState(false);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvBatchId, setCsvBatchId] = useState('');

  const [historyStudent, setHistoryStudent] = useState<{ student: Student; history: any[] } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Student | null>(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set('search', search.trim());
      if (batchFilter) params.set('batch_id', batchFilter);
      const [sList, bList] = await Promise.all([
        apiRequest<Student[]>(`/admin/students?${params.toString()}`),
        apiRequest<Batch[]>('/admin/batches'),
      ]);
      setStudents(sList);
      setBatches(bList);
    } catch (err: any) {
      showToast(err.message || 'Failed to load students', 'error');
    } finally {
      setLoading(false);
    }
  }, [search, batchFilter, showToast]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const openCreateModal = () => {
    setEditingStudent(null);
    setFormData({ full_name: '', username: '', email: '', phone: '', password: '', batch_ids: [] });
    setShowFormModal(true);
  };

  const openEditModal = (s: Student) => {
    setEditingStudent(s);
    setFormData({
      full_name: s.full_name,
      username: s.username,
      email: s.email,
      phone: s.phone || '',
      password: '',
      batch_ids: s.batches.map((b) => b.id),
    });
    setShowFormModal(true);
  };

  const handleGeneratePassword = async () => {
    try {
      const res = await apiRequest<{ password: string }>('/admin/students/generate-password', { method: 'POST' });
      setFormData((f) => ({ ...f, password: res.password }));
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const handleSubmitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editingStudent) {
        const payload: any = {
          full_name: formData.full_name,
          username: formData.username,
          email: formData.email,
          phone: formData.phone || null,
          batch_ids: formData.batch_ids,
        };
        if (formData.password.trim()) payload.password = formData.password;
        await apiRequest(`/admin/students/${editingStudent.id}`, {
          method: 'PUT',
          body: JSON.stringify(payload),
        });
        showToast('Student updated successfully.', 'success');
      } else {
        const res = await apiRequest<{ student: Student; temporary_password?: string }>('/admin/students', {
          method: 'POST',
          body: JSON.stringify({
            full_name: formData.full_name,
            username: formData.username,
            email: formData.email,
            phone: formData.phone || null,
            password: formData.password.trim() || null,
            batch_ids: formData.batch_ids,
          }),
        });
        if (res.temporary_password || formData.password) {
          setCreatedCredentials({
            username: res.student.username,
            password: res.temporary_password || formData.password,
          });
        }
        showToast('Student account created.', 'success');
      }
      setShowFormModal(false);
      fetchData();
    } catch (err: any) {
      showToast(err.message || 'Save failed', 'error');
    }
  };

  const handleToggleActive = async (s: Student) => {
    try {
      await apiRequest(`/admin/students/${s.id}`, {
        method: 'PUT',
        body: JSON.stringify({ is_active: !s.is_active }),
      });
      showToast(`Student ${s.is_active ? 'deactivated' : 'activated'}.`, 'info');
      fetchData();
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await apiRequest(`/admin/students/${deleteTarget.id}`, { method: 'DELETE' });
      showToast('Student removed.', 'success');
      setDeleteTarget(null);
      fetchData();
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const handleViewHistory = async (s: Student) => {
    try {
      const res = await apiRequest<{ student: Student; history: any[] }>(`/admin/students/${s.id}/history`);
      setHistoryStudent(res);
    } catch (err: any) {
      showToast(err.message, 'error');
    }
  };

  const handleCsvUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!csvFile) return;
    const fd = new FormData();
    fd.append('file', csvFile);
    const qs = csvBatchId ? `?batch_id=${encodeURIComponent(csvBatchId)}` : '';
    try {
      const res = await apiRequest<{ created_count: number; skipped_count: number }>(`/admin/students/import-csv${qs}`, {
        method: 'POST',
        body: fd,
      });
      showToast(`Imported ${res.created_count} students (${res.skipped_count} skipped).`, 'success');
      setShowCsvModal(false);
      setCsvFile(null);
      fetchData();
    } catch (err: any) {
      showToast(err.message || 'CSV import failed', 'error');
    }
  };

  const toggleBatchSelection = (bid: string) => {
    setFormData((f) => ({
      ...f,
      batch_ids: f.batch_ids.includes(bid) ? f.batch_ids.filter((id) => id !== bid) : [...f.batch_ids, bid],
    }));
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Student Management</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Create and manage student accounts. Public student self-registration is disabled.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setShowCsvModal(true)}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-4 py-2 text-sm font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <Upload className="w-4 h-4" /> Import CSV
          </button>
          <button
            onClick={openCreateModal}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 text-sm font-semibold shadow-sm"
          >
            <Plus className="w-4 h-4" /> Add Student
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, username, email, or student code..."
            className="w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 pl-10 pr-4 py-2 text-sm outline-none focus:border-indigo-500"
          />
        </div>
        <select
          value={batchFilter}
          onChange={(e) => setBatchFilter(e.target.value)}
          className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-3.5 py-2 text-sm outline-none"
        >
          <option value="">All Batches</option>
          {batches.map((b) => (
            <option key={b.id} value={b.id}>{b.name}</option>
          ))}
        </select>
      </div>

      {/* Credentials One-Time Banner */}
      {createdCredentials && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 dark:bg-emerald-950/60 dark:border-emerald-800 p-4 flex items-center justify-between gap-4">
          <div className="text-sm">
            <span className="font-semibold text-emerald-900 dark:text-emerald-200">New Student Credentials:</span>{' '}
            Username <code className="font-mono font-bold">{createdCredentials.username}</code> | Password{' '}
            <code className="font-mono font-bold">{createdCredentials.password}</code>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                navigator.clipboard.writeText(`Username: ${createdCredentials.username}\nPassword: ${createdCredentials.password}`);
                showToast('Credentials copied to clipboard', 'success');
              }}
              className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-3 py-1.5 text-xs font-semibold"
            >
              <Copy className="w-3.5 h-3.5" /> Copy
            </button>
            <button onClick={() => setCreatedCredentials(null)} className="text-xs text-emerald-700 underline">
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Table */}
      {loading ? (
        <LoadingSpinner />
      ) : students.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-12 text-center text-sm text-slate-500">
          No students match your criteria. Click "Add Student" or "Import CSV" to enroll students.
        </div>
      ) : (
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs uppercase text-slate-500 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3">Student</th>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Username / Email</th>
                <th className="px-4 py-3">Batches</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {students.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-medium text-slate-900 dark:text-white">{s.full_name}</td>
                  <td className="px-4 py-3 font-mono text-xs text-indigo-600 dark:text-indigo-400">{s.student_code}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium">{s.username}</div>
                    <div className="text-xs text-slate-500">{s.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {s.batches.length === 0 ? (
                        <span className="text-xs text-slate-400">Unassigned</span>
                      ) : (
                        s.batches.map((b) => (
                          <span key={b.id} className="px-2 py-0.5 rounded-md bg-indigo-50 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300 text-xs">
                            {b.name}
                          </span>
                        ))
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                        s.is_active
                          ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
                          : 'bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                      }`}
                    >
                      {s.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                    <button onClick={() => handleViewHistory(s)} title="Exam History" className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300">
                      <History className="w-4 h-4" />
                    </button>
                    <button onClick={() => openEditModal(s)} title="Edit" className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-indigo-600">
                      <Edit3 className="w-4 h-4" />
                    </button>
                    <button onClick={() => handleToggleActive(s)} title={s.is_active ? 'Deactivate' : 'Activate'} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-amber-600">
                      {s.is_active ? <UserMinus className="w-4 h-4" /> : <UserCheck className="w-4 h-4" />}
                    </button>
                    <button onClick={() => setDeleteTarget(s)} title="Delete" className="p-1.5 rounded-lg hover:bg-rose-50 dark:hover:bg-rose-950 text-rose-600">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Create/Edit Modal */}
      <Modal
        open={showFormModal}
        onClose={() => setShowFormModal(false)}
        title={editingStudent ? 'Edit Student' : 'Add New Student'}
        size="lg"
        onSubmit={handleSubmitForm}
        footer={
          <>
            <button
              type="button"
              onClick={() => setShowFormModal(false)}
              className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
            >
              {editingStudent ? 'Save Changes' : 'Create Student'}
            </button>
          </>
        }
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium mb-1">Full Name *</label>
            <input
              required
              value={formData.full_name}
              onChange={(e) => setFormData({ ...formData, full_name: e.target.value })}
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Username *</label>
            <input
              required
              value={formData.username}
              onChange={(e) => setFormData({ ...formData, username: e.target.value })}
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Email *</label>
            <input
              type="email"
              required
              value={formData.email}
              onChange={(e) => setFormData({ ...formData, email: e.target.value })}
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Phone</label>
            <input
              value={formData.phone}
              onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1">
            {editingStudent ? 'New Password (leave blank to keep current)' : 'Password (leave blank to auto-generate)'}
          </label>
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={formData.password}
              onChange={(e) => setFormData({ ...formData, password: e.target.value })}
              placeholder="Min 6 characters"
              className="flex-1 min-w-[180px] rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm font-mono"
            />
            <button
              type="button"
              onClick={handleGeneratePassword}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800"
            >
              <KeyRound className="w-3.5 h-3.5" /> Generate
            </button>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1.5">Assign Batches</label>
          <div className="flex flex-wrap gap-2 p-2.5 rounded-xl border border-slate-200 dark:border-slate-800">
            {batches.length === 0 && <span className="text-xs text-slate-400">No batches created yet.</span>}
            {batches.map((b) => (
              <label key={b.id} className="inline-flex items-center gap-1.5 text-xs bg-slate-100 dark:bg-slate-800 px-2.5 py-1 rounded-lg cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.batch_ids.includes(b.id)}
                  onChange={() => toggleBatchSelection(b.id)}
                />
                {b.name}
              </label>
            ))}
          </div>
        </div>
      </Modal>

      {/* CSV Import Modal */}
      <Modal
        open={showCsvModal}
        onClose={() => setShowCsvModal(false)}
        title="Import Students via CSV"
        size="md"
        onSubmit={handleCsvUpload}
        footer={
          <>
            <button type="button" onClick={() => setShowCsvModal(false)} className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-sm">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold">
              Upload &amp; Import
            </button>
          </>
        }
      >
        <p className="text-xs text-slate-500">
          CSV columns required: <code>full_name,username,email</code> (optional: <code>phone,password</code>).
        </p>
        <select
          value={csvBatchId}
          onChange={(e) => setCsvBatchId(e.target.value)}
          className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
        >
          <option value="">No initial batch</option>
          {batches.map((b) => (
            <option key={b.id} value={b.id}>{b.name}</option>
          ))}
        </select>
        <input
          type="file"
          accept=".csv"
          required
          onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
          className="w-full text-sm"
        />
      </Modal>

      {/* History Modal */}
      <Modal
        open={Boolean(historyStudent)}
        onClose={() => setHistoryStudent(null)}
        title={historyStudent ? `${historyStudent.student.full_name} — Exam History` : ''}
        subtitle={historyStudent?.student.student_code}
        size="2xl"
        footer={
          <button
            type="button"
            onClick={() => setHistoryStudent(null)}
            className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-sm font-medium"
          >
            Close
          </button>
        }
      >
        {historyStudent && (
          historyStudent.history.length === 0 ? (
            <p className="text-sm text-slate-500 py-6 text-center">No exam attempts recorded yet.</p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {historyStudent.history.map((h) => (
                <div key={h.attempt_id} className="py-3 flex justify-between items-center gap-3 text-sm">
                  <div className="min-w-0">
                    <div className="font-semibold truncate">{h.exam_title}</div>
                    <div className="text-xs text-slate-500">Status: {h.status} • Warnings: {h.warning_count}</div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="font-bold">{h.total_score} / {h.max_score} ({h.percentage}%)</div>
                    <div className={`text-xs font-semibold ${h.passed ? 'text-emerald-600' : 'text-rose-600'}`}>
                      {h.passed ? 'Passed' : 'Failed'}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )
        )}
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Student Account"
        message={`Are you sure you want to permanently remove ${deleteTarget?.full_name}? Their exam attempts and records will also be deleted.`}
        confirmLabel="Delete Student"
        danger
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
};
