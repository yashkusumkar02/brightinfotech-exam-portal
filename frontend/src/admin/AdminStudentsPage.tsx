import React, { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  Award,
  CheckCircle2,
  Copy,
  Edit3,
  Eye,
  KeyRound,
  Layers,
  LayoutGrid,
  List,
  Plus,
  Search,
  Trash2,
  Upload,
  UserCheck,
  UserMinus,
  Users,
} from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import { Batch, Student } from '../types';

interface EnrichedStudent extends Student {
  exams_completed?: number;
  average_score?: number;
  visualization_sessions?: number;
}

interface BatchDirectorySummary {
  id: string;
  name: string;
  course_name: string;
  description?: string | null;
  is_active: boolean;
  total_students: number;
  active_students: number;
  inactive_students: number;
  created_at?: string | null;
}

interface DirectoryResponse {
  batches: BatchDirectorySummary[];
  students: EnrichedStudent[];
}

interface StudentProfileDetail {
  student: Student;
  history: {
    attempt_id: string;
    exam_title: string;
    status: string;
    warning_count: number;
    total_score: number;
    max_score: number;
    percentage: number;
    passed: boolean;
  }[];
  visualization_sessions?: {
    id: string;
    title: string;
    status: string;
    total_steps: number;
    concept_tags: string[];
    created_at?: string | null;
  }[];
  visualization_count?: number;
}

export const AdminStudentsPage: React.FC = () => {
  const { showToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [students, setStudents] = useState<EnrichedStudent[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [batchSummaries, setBatchSummaries] = useState<BatchDirectorySummary[]>([]);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState('');
  const [batchFilter, setBatchFilter] = useState(searchParams.get('batch') || '');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('all');
  const [sortBy, setSortBy] = useState<'name' | 'exams' | 'visualizations'>('name');
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid');
  const [page, setPage] = useState(1);
  const pageSize = 12;

  const [showFormModal, setShowFormModal] = useState(false);
  const [editingStudent, setEditingStudent] = useState<Student | null>(null);
  const [createdCredentials, setCreatedCredentials] = useState<{ username: string; password: string } | null>(null);
  const [showCsvModal, setShowCsvModal] = useState(false);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvBatchId, setCsvBatchId] = useState('');
  const [deleteTarget, setDeleteTarget] = useState<Student | null>(null);
  const [profileStudent, setProfileStudent] = useState<StudentProfileDetail | null>(null);

  const [formData, setFormData] = useState({
    full_name: '',
    username: '',
    email: '',
    phone: '',
    password: '',
    batch_ids: [] as string[],
  });

  const fetchData = async () => {
    setLoading(true);
    try {
      const [dirRes, rawStudents, rawBatches] = await Promise.all([
        apiRequest<DirectoryResponse>('/admin/students/directory').catch(() => null),
        apiRequest<Student[]>('/admin/students').catch(() => []),
        apiRequest<Batch[]>('/admin/batches').catch(() => []),
      ]);

      if (dirRes && Array.isArray(dirRes.students)) {
        setStudents(dirRes.students);
        setBatchSummaries(Array.isArray(dirRes.batches) ? dirRes.batches : []);
      } else {
        setStudents(Array.isArray(rawStudents) ? rawStudents : []);
        setBatchSummaries(
          (Array.isArray(rawBatches) ? rawBatches : []).map((b) => ({
            id: b.id,
            name: b.name,
            course_name: b.course_name,
            description: b.description,
            is_active: b.is_active,
            total_students: b.student_count || 0,
            active_students: b.student_count || 0,
            inactive_students: 0,
            created_at: b.created_at,
          })),
        );
      }
      setBatches(Array.isArray(rawBatches) ? rawBatches : []);
    } catch (err: any) {
      showToast(err.message || 'Failed to load students', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  useEffect(() => {
    const paramBatch = searchParams.get('batch') || '';
    if (paramBatch !== batchFilter) {
      setBatchFilter(paramBatch);
      setPage(1);
    }
  }, [searchParams]);

  const handleSelectBatch = (bid: string) => {
    setBatchFilter(bid);
    setPage(1);
    if (bid) {
      setSearchParams({ batch: bid });
    } else {
      setSearchParams({});
    }
  };

  const filteredStudents = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = students.filter((s) => {
      if (batchFilter && !(s.batches || []).some((b) => b.id === batchFilter)) {
        return false;
      }
      if (statusFilter === 'active' && !s.is_active) return false;
      if (statusFilter === 'inactive' && s.is_active) return false;
      if (!q) return true;
      return (
        s.full_name.toLowerCase().includes(q) ||
        s.username.toLowerCase().includes(q) ||
        s.email.toLowerCase().includes(q) ||
        s.student_code.toLowerCase().includes(q)
      );
    });

    const sorted = [...list];
    sorted.sort((a, b) => {
      if (sortBy === 'exams') {
        return (b.exams_completed || 0) - (a.exams_completed || 0);
      }
      if (sortBy === 'visualizations') {
        return (b.visualization_sessions || 0) - (a.visualization_sessions || 0);
      }
      return a.full_name.localeCompare(b.full_name);
    });
    return sorted;
  }, [students, batchFilter, statusFilter, search, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filteredStudents.length / pageSize));
  const paginatedStudents = useMemo(() => {
    const safePage = Math.min(page, totalPages);
    const start = (safePage - 1) * pageSize;
    return filteredStudents.slice(start, start + pageSize);
  }, [filteredStudents, page, totalPages]);

  const selectedBatchSummary = useMemo(
    () => batchSummaries.find((b) => b.id === batchFilter) || null,
    [batchSummaries, batchFilter],
  );

  const openCreateModal = () => {
    setEditingStudent(null);
    setFormData({
      full_name: '',
      username: '',
      email: '',
      phone: '',
      password: '',
      batch_ids: batchFilter ? [batchFilter] : [],
    });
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
      batch_ids: (s.batches || []).map((b) => b.id),
    });
    setShowFormModal(true);
  };

  const handleGeneratePassword = () => {
    const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789@#';
    let pwd = '';
    for (let i = 0; i < 10; i++) {
      pwd += chars[Math.floor(Math.random() * chars.length)];
    }
    setFormData((f) => ({ ...f, password: pwd }));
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
        if (formData.password.trim()) {
          payload.password = formData.password.trim();
        }
        await apiRequest(`/admin/students/${editingStudent.id}`, {
          method: 'PUT',
          body: JSON.stringify(payload),
        });
        showToast('Student updated successfully.', 'success');
      } else {
        const pwd = formData.password.trim() || Math.random().toString(36).slice(-8) + 'A1!';
        const res = await apiRequest<any>('/admin/students', {
          method: 'POST',
          body: JSON.stringify({
            full_name: formData.full_name,
            username: formData.username,
            email: formData.email,
            phone: formData.phone || null,
            password: pwd,
            batch_ids: formData.batch_ids,
          }),
        });
        const createdUsername = res?.student?.username || res?.username || formData.username;
        const createdPassword = res?.initial_password || pwd;
        setCreatedCredentials({ username: createdUsername, password: createdPassword });
        showToast('Student account created.', 'success');
      }
      setShowFormModal(false);
      fetchData();
    } catch (err: any) {
      showToast(err.message || 'Operation failed', 'error');
    }
  };

  const handleToggleActive = async (s: Student) => {
    try {
      await apiRequest(`/admin/students/${s.id}`, {
        method: 'PUT',
        body: JSON.stringify({ is_active: !s.is_active }),
      });
      showToast(`Student ${s.is_active ? 'deactivated' : 'activated'}.`, 'success');
      fetchData();
    } catch (err: any) {
      showToast(err.message || 'Failed to update status', 'error');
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

  const handleViewProfile = async (s: Student) => {
    try {
      const res = await apiRequest<StudentProfileDetail>(`/admin/students/${s.id}/history`);
      setProfileStudent(res);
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

  const getInitials = (name: string) =>
    (name || 'S')
      .split(' ')
      .map((p) => p[0])
      .join('')
      .slice(0, 2)
      .toUpperCase();

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-orange-600">
            <Users className="w-3.5 h-3.5" /> Batch-Wise Student Directory
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">Student Management</h1>
          <p className="text-sm text-neutral-500">
            Browse students by batch, inspect learning &amp; exam profiles, or enroll new accounts.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setShowCsvModal(true)}
            className="inline-flex items-center gap-2 rounded-xl border border-neutral-300 bg-white px-4 py-2 text-sm font-medium text-neutral-700 hover:bg-neutral-50"
          >
            <Upload className="w-4 h-4" /> Import CSV
          </button>
          <button
            onClick={openCreateModal}
            className="inline-flex items-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2 text-sm font-semibold shadow-sm"
          >
            <Plus className="w-4 h-4" /> Add Student
          </button>
        </div>
      </div>

      {/* 7.1 Batch-Wise Cards Directory */}
      {!selectedBatchSummary && batchSummaries.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-neutral-600 flex items-center gap-2">
              <Layers className="w-4 h-4 text-orange-600" /> Batches ({batchSummaries.length})
            </h2>
            <span className="text-xs text-neutral-500">Select a batch card to filter students inside that cohort</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {batchSummaries.map((b) => (
              <div
                key={b.id}
                className="rounded-2xl bg-white border border-neutral-200 p-4 shadow-sm hover:border-orange-300 transition flex flex-col justify-between gap-3"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-bold text-neutral-900 text-sm truncate">{b.name}</h3>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                        b.is_active ? 'bg-emerald-100 text-emerald-700' : 'bg-neutral-100 text-neutral-600'
                      }`}
                    >
                      {b.is_active ? 'Active' : 'Archived'}
                    </span>
                  </div>
                  <p className="text-xs text-neutral-500 truncate mt-0.5">{b.course_name}</p>
                </div>

                <div className="grid grid-cols-3 gap-2 rounded-xl bg-neutral-50 border border-neutral-100 p-2 text-center text-xs">
                  <div>
                    <div className="text-[10px] text-neutral-500">Total</div>
                    <div className="font-bold text-neutral-900">{b.total_students}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-emerald-600">Active</div>
                    <div className="font-bold text-emerald-700">{b.active_students}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-neutral-500">Inactive</div>
                    <div className="font-bold text-neutral-600">{b.inactive_students}</div>
                  </div>
                </div>

                <button
                  onClick={() => handleSelectBatch(b.id)}
                  className="w-full rounded-xl bg-orange-50 hover:bg-orange-100 text-orange-700 py-2 text-xs font-semibold transition"
                >
                  View Students →
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Selected Batch Banner */}
      {selectedBatchSummary && (
        <div className="rounded-2xl bg-neutral-900 text-white p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <button
              onClick={() => handleSelectBatch('')}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-orange-400 hover:text-orange-300"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> Back to Batches
            </button>
            <h2 className="text-lg font-bold">{selectedBatchSummary.name}</h2>
            <p className="text-xs text-neutral-300">
              {selectedBatchSummary.course_name} • {selectedBatchSummary.total_students} Total Students ({selectedBatchSummary.active_students} active)
            </p>
          </div>
          <button
            onClick={() => handleSelectBatch('')}
            className="rounded-xl bg-white/10 hover:bg-white/20 px-3.5 py-2 text-xs font-semibold"
          >
            Show All Batches
          </button>
        </div>
      )}

      {/* Filter & View Bar */}
      <div className="flex flex-col lg:flex-row gap-3 items-stretch lg:items-center justify-between">
        <div className="flex flex-1 flex-wrap gap-2.5">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-4 h-4 text-neutral-400 absolute left-3.5 top-3" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search by name, username, email, or student code..."
              className="w-full rounded-xl border border-neutral-200 bg-white pl-10 pr-4 py-2 text-sm outline-none focus:border-orange-500"
            />
          </div>
          <select
            value={batchFilter}
            onChange={(e) => handleSelectBatch(e.target.value)}
            className="rounded-xl border border-neutral-200 bg-white px-3.5 py-2 text-sm outline-none"
          >
            <option value="">All Batches</option>
            {batches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as any);
              setPage(1);
            }}
            className="rounded-xl border border-neutral-200 bg-white px-3.5 py-2 text-sm outline-none"
          >
            <option value="all">All Status</option>
            <option value="active">Active Only</option>
            <option value="inactive">Inactive Only</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as any)}
            className="rounded-xl border border-neutral-200 bg-white px-3.5 py-2 text-sm outline-none"
          >
            <option value="name">Sort: Name (A–Z)</option>
            <option value="exams">Sort: Exams Completed</option>
            <option value="visualizations">Sort: Visualizer Runs</option>
          </select>
        </div>

        <div className="inline-flex rounded-xl border border-neutral-200 bg-white p-1 self-start">
          <button
            onClick={() => setViewMode('grid')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
              viewMode === 'grid' ? 'bg-orange-600 text-white' : 'text-neutral-600 hover:bg-neutral-100'
            }`}
          >
            <LayoutGrid className="w-3.5 h-3.5" /> Grid
          </button>
          <button
            onClick={() => setViewMode('list')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
              viewMode === 'list' ? 'bg-orange-600 text-white' : 'text-neutral-600 hover:bg-neutral-100'
            }`}
          >
            <List className="w-3.5 h-3.5" /> Table
          </button>
        </div>
      </div>

      {/* Credentials One-Time Banner */}
      {createdCredentials && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 flex items-center justify-between gap-4">
          <div className="text-sm">
            <span className="font-semibold text-emerald-900">New Student Credentials:</span> Username{' '}
            <code className="font-mono font-bold">{createdCredentials.username}</code> | Password{' '}
            <code className="font-mono font-bold">{createdCredentials.password}</code>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                navigator.clipboard.writeText(
                  `Username: ${createdCredentials.username}\nPassword: ${createdCredentials.password}`,
                );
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

      {/* Directory Content */}
      {loading ? (
        <LoadingSpinner label="Loading student directory..." />
      ) : filteredStudents.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-12 text-center text-sm text-neutral-500">
          No students match your criteria. Click "Add Student" or "Import CSV" to enroll students.
        </div>
      ) : viewMode === 'grid' ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {paginatedStudents.map((s) => (
            <div
              key={s.id}
              className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm hover:border-orange-300 transition flex flex-col justify-between gap-4"
            >
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-10 h-10 rounded-xl bg-orange-100 text-orange-700 font-bold text-sm flex items-center justify-center shrink-0">
                      {getInitials(s.full_name)}
                    </div>
                    <div className="min-w-0">
                      <h3 className="font-bold text-neutral-900 text-sm truncate">{s.full_name}</h3>
                      <p className="text-xs font-mono text-orange-600 font-semibold">{s.student_code}</p>
                    </div>
                  </div>
                  <span
                    className={`shrink-0 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                      s.is_active ? 'bg-emerald-100 text-emerald-700' : 'bg-neutral-200 text-neutral-600'
                    }`}
                  >
                    {s.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>

                <div className="text-xs text-neutral-500 truncate">{s.email}</div>

                <div className="flex flex-wrap gap-1">
                  {s.batches.length === 0 ? (
                    <span className="text-[11px] text-neutral-400">Unassigned</span>
                  ) : (
                    s.batches.map((b) => (
                      <span key={b.id} className="px-2 py-0.5 rounded-md bg-orange-50 text-orange-700 text-[11px] font-medium">
                        {b.name}
                      </span>
                    ))
                  )}
                </div>

                <div className="grid grid-cols-3 gap-2 rounded-xl bg-neutral-50 border border-neutral-100 p-2 text-center text-[11px]">
                  <div>
                    <div className="text-neutral-500">Exams</div>
                    <div className="font-bold text-neutral-900">{s.exams_completed ?? 0}</div>
                  </div>
                  <div>
                    <div className="text-neutral-500">Avg</div>
                    <div className="font-bold text-orange-600">{s.average_score ?? 0}%</div>
                  </div>
                  <div>
                    <div className="text-neutral-500">Visualizer</div>
                    <div className="font-bold text-neutral-900">{s.visualization_sessions ?? 0}</div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between gap-1.5 pt-2 border-t border-neutral-100">
                <button
                  onClick={() => handleViewProfile(s)}
                  className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-neutral-900 hover:bg-neutral-800 text-white py-1.5 text-xs font-semibold transition"
                >
                  <Eye className="w-3.5 h-3.5" /> View Profile
                </button>
                <button
                  onClick={() => openEditModal(s)}
                  title="Edit"
                  className="p-1.5 rounded-lg hover:bg-orange-50 text-orange-600"
                >
                  <Edit3 className="w-4 h-4" />
                </button>
                <button
                  onClick={() => handleToggleActive(s)}
                  title={s.is_active ? 'Deactivate' : 'Activate'}
                  className="p-1.5 rounded-lg hover:bg-amber-50 text-amber-600"
                >
                  {s.is_active ? <UserMinus className="w-4 h-4" /> : <UserCheck className="w-4 h-4" />}
                </button>
                <button
                  onClick={() => setDeleteTarget(s)}
                  title="Delete"
                  className="p-1.5 rounded-lg hover:bg-rose-50 text-rose-600"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-2xl bg-white border border-neutral-200 shadow-sm overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-neutral-50 text-xs uppercase text-neutral-500">
              <tr>
                <th className="px-4 py-3">Student</th>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Username / Email</th>
                <th className="px-4 py-3">Batches</th>
                <th className="px-4 py-3">Exams / Viz</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100">
              {paginatedStudents.map((s) => (
                <tr key={s.id} className="hover:bg-neutral-50">
                  <td className="px-4 py-3 font-medium text-neutral-900">{s.full_name}</td>
                  <td className="px-4 py-3 font-mono text-xs text-orange-600">{s.student_code}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium">{s.username}</div>
                    <div className="text-xs text-neutral-500">{s.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {s.batches.length === 0 ? (
                        <span className="text-xs text-neutral-400">Unassigned</span>
                      ) : (
                        s.batches.map((b) => (
                          <span key={b.id} className="px-2 py-0.5 rounded-md bg-orange-50 text-orange-700 text-xs">
                            {b.name}
                          </span>
                        ))
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-neutral-600">
                    {s.exams_completed ?? 0} exams • {s.visualization_sessions ?? 0} viz
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                        s.is_active ? 'bg-emerald-100 text-emerald-700' : 'bg-neutral-200 text-neutral-600'
                      }`}
                    >
                      {s.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                    <button
                      onClick={() => handleViewProfile(s)}
                      title="View Profile"
                      className="p-1.5 rounded-lg hover:bg-neutral-100 text-neutral-700"
                    >
                      <Eye className="w-4 h-4" />
                    </button>
                    <button onClick={() => openEditModal(s)} title="Edit" className="p-1.5 rounded-lg hover:bg-orange-50 text-orange-600">
                      <Edit3 className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => handleToggleActive(s)}
                      title={s.is_active ? 'Deactivate' : 'Activate'}
                      className="p-1.5 rounded-lg hover:bg-amber-50 text-amber-600"
                    >
                      {s.is_active ? <UserMinus className="w-4 h-4" /> : <UserCheck className="w-4 h-4" />}
                    </button>
                    <button onClick={() => setDeleteTarget(s)} title="Delete" className="p-1.5 rounded-lg hover:bg-rose-50 text-rose-600">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-neutral-600">
          <span>
            Showing {(Math.min(page, totalPages) - 1) * pageSize + 1}–
            {Math.min(Math.min(page, totalPages) * pageSize, filteredStudents.length)} of {filteredStudents.length} students
          </span>
          <div className="flex items-center gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-3 py-1.5 rounded-lg border border-neutral-200 bg-white disabled:opacity-40"
            >
              Previous
            </button>
            <span className="font-semibold">
              Page {Math.min(page, totalPages)} / {totalPages}
            </span>
            <button
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="px-3 py-1.5 rounded-lg border border-neutral-200 bg-white disabled:opacity-40"
            >
              Next
            </button>
          </div>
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
              className="px-4 py-2 rounded-xl border border-neutral-300 text-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold"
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
              className="w-full rounded-xl border border-neutral-300 bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Username *</label>
            <input
              required
              value={formData.username}
              onChange={(e) => setFormData({ ...formData, username: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Email *</label>
            <input
              type="email"
              required
              value={formData.email}
              onChange={(e) => setFormData({ ...formData, email: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Phone</label>
            <input
              value={formData.phone}
              onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
              className="w-full rounded-xl border border-neutral-300 bg-transparent px-3 py-2 text-sm"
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
              className="flex-1 min-w-[180px] rounded-xl border border-neutral-300 bg-transparent px-3 py-2 text-sm font-mono"
            />
            <button
              type="button"
              onClick={handleGeneratePassword}
              className="inline-flex items-center gap-1.5 rounded-xl border border-neutral-300 px-3 py-2 text-xs font-semibold hover:bg-neutral-50"
            >
              <KeyRound className="w-3.5 h-3.5" /> Generate
            </button>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1.5">Assign Batches</label>
          <div className="flex flex-wrap gap-2 p-2.5 rounded-xl border border-neutral-200">
            {batches.length === 0 && <span className="text-xs text-neutral-400">No batches created yet.</span>}
            {batches.map((b) => (
              <label key={b.id} className="inline-flex items-center gap-1.5 text-xs bg-neutral-100 px-2.5 py-1 rounded-lg cursor-pointer">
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
            <button type="button" onClick={() => setShowCsvModal(false)} className="px-4 py-2 rounded-xl border border-neutral-300 text-sm">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold">
              Upload &amp; Import
            </button>
          </>
        }
      >
        <p className="text-xs text-neutral-500">
          CSV columns required: <code>full_name,username,email</code> (optional: <code>phone,password</code>).
        </p>
        <select
          value={csvBatchId}
          onChange={(e) => setCsvBatchId(e.target.value)}
          className="w-full rounded-xl border border-neutral-300 bg-transparent px-3 py-2 text-sm"
        >
          <option value="">No initial batch</option>
          {batches.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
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

      {/* 7.3 Student Profile Modal */}
      <Modal
        open={Boolean(profileStudent)}
        onClose={() => setProfileStudent(null)}
        title={profileStudent ? `${profileStudent.student.full_name} — Student Profile` : ''}
        subtitle={profileStudent ? `${profileStudent.student.student_code} • ${profileStudent.student.email}` : undefined}
        size="2xl"
        footer={
          <button
            type="button"
            onClick={() => setProfileStudent(null)}
            className="px-4 py-2 rounded-xl bg-neutral-900 text-white text-sm font-semibold"
          >
            Close
          </button>
        }
      >
        {profileStudent && (
          <div className="space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                <div className="text-neutral-500">Account Status</div>
                <div className="font-bold text-sm mt-1 flex items-center gap-1.5 text-neutral-900">
                  <CheckCircle2 className={`w-4 h-4 ${profileStudent.student.is_active ? 'text-emerald-600' : 'text-neutral-400'}`} />
                  {profileStudent.student.is_active ? 'Active' : 'Inactive'}
                </div>
              </div>
              <div className="rounded-xl bg-neutral-50 border border-neutral-200 p-3">
                <div className="text-neutral-500">Exams Attempted</div>
                <div className="font-bold text-sm mt-1 text-neutral-900">{profileStudent.history.length}</div>
              </div>
              <div className="rounded-xl bg-orange-50 border border-orange-200 p-3">
                <div className="text-orange-700">Code Visualizations</div>
                <div className="font-bold text-sm mt-1 text-orange-700">
                  {profileStudent.visualization_count ?? (profileStudent.visualization_sessions || []).length}
                </div>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-neutral-500 mb-2">Batches</h3>
              <div className="flex flex-wrap gap-1.5">
                {(profileStudent.student.batches || []).length === 0 ? (
                  <span className="text-xs text-neutral-400">No batches assigned.</span>
                ) : (
                  profileStudent.student.batches.map((b) => (
                    <span key={b.id} className="px-2.5 py-1 rounded-lg bg-orange-50 text-orange-700 text-xs font-semibold">
                      {b.name}
                    </span>
                  ))
                )}
              </div>
            </div>

            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-neutral-500 mb-2 flex items-center gap-1.5">
                <Award className="w-3.5 h-3.5 text-orange-600" /> Examination History
              </h3>
              {profileStudent.history.length === 0 ? (
                <p className="text-xs text-neutral-500 py-3">No exam attempts recorded yet.</p>
              ) : (
                <div className="divide-y divide-neutral-100 border border-neutral-200 rounded-xl px-3">
                  {profileStudent.history.map((h) => (
                    <div key={h.attempt_id} className="py-2.5 flex justify-between items-center gap-3 text-sm">
                      <div className="min-w-0">
                        <div className="font-semibold text-neutral-900 truncate">{h.exam_title}</div>
                        <div className="text-xs text-neutral-500">
                          Status: {h.status} • Warnings: {h.warning_count}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="font-bold text-neutral-900">
                          {h.total_score} / {h.max_score} ({h.percentage}%)
                        </div>
                        <div className={`text-xs font-semibold ${h.passed ? 'text-emerald-600' : 'text-rose-600'}`}>
                          {h.passed ? 'Passed' : 'Failed'}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-neutral-500 mb-2 flex items-center gap-1.5">
                <Eye className="w-3.5 h-3.5 text-orange-600" /> Recent Code Visualization Activity
              </h3>
              {(profileStudent.visualization_sessions || []).length === 0 ? (
                <p className="text-xs text-neutral-500 py-3">No visualization runs logged yet.</p>
              ) : (
                <div className="divide-y divide-neutral-100 border border-neutral-200 rounded-xl px-3">
                  {(profileStudent.visualization_sessions || []).map((v) => (
                    <div key={v.id} className="py-2.5 flex items-center justify-between gap-3 text-xs">
                      <div className="min-w-0">
                        <div className="font-semibold text-neutral-900 truncate">{v.title}</div>
                        <div className="text-neutral-500 truncate">
                          {(v.concept_tags || []).join(', ') || 'General Python'}
                        </div>
                      </div>
                      <span className="shrink-0 px-2 py-0.5 rounded-full bg-orange-50 text-orange-700 font-semibold">
                        {v.total_steps} steps
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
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
