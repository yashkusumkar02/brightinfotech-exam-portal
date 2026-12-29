import React, { useEffect, useState } from 'react';
import { CheckCircle2, Database, Lock, ShieldCheck, UserCheck, UserMinus } from 'lucide-react';
import { Modal } from './Modal';
import { LoadingSpinner } from './LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

const LIBRARY_CHECKBOXES = [
  { id: 'python_foundation', label: 'Python Foundation' },
  { id: 'numpy', label: 'NumPy' },
  { id: 'pandas', label: 'Pandas' },
  { id: 'matplotlib', label: 'Matplotlib' },
  { id: 'seaborn', label: 'Seaborn' },
  { id: 'projects', label: 'Real-World Projects' },
];

const STATUS_OPTIONS = [
  { value: 'not_started', label: 'Not Started' },
  { value: 'learning', label: 'Learning' },
  { value: 'practicing', label: 'Practicing' },
  { value: 'completed', label: 'Completed' },
  { value: 'paused', label: 'Paused' },
];

interface Props {
  batchId: string | null;
  batchName?: string;
  onClose: () => void;
  onSaved: () => void;
}

export const BatchAnalyticsAccessModal: React.FC<Props> = ({ batchId, batchName, onClose, onSaved }) => {
  const { showToast } = useToast();
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [isEnabled, setIsEnabled] = useState(false);
  const [learningStatus, setLearningStatus] = useState('not_started');
  const [enabledLibraries, setEnabledLibraries] = useState<string[]>([]);
  const [students, setStudents] = useState<any[]>([]);
  const [updatingStudentId, setUpdatingStudentId] = useState<string | null>(null);

  const loadBatchAccess = async (targetBatchId: string) => {
    setLoading(true);
    try {
      const res = await apiRequest<any>(`/admin/batches/${targetBatchId}/analytics-access`);
      setIsEnabled(Boolean(res.is_enabled));
      setLearningStatus(res.learning_status || (res.is_enabled ? 'learning' : 'not_started'));
      setEnabledLibraries(Array.isArray(res.enabled_libraries) ? res.enabled_libraries : []);
      setStudents(Array.isArray(res.students) ? res.students : []);
    } catch (err: any) {
      showToast(err.message || 'Failed to load batch module access', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (batchId) {
      loadBatchAccess(batchId);
    }
  }, [batchId]);

  const toggleEnabled = (nextEnabled: boolean) => {
    setIsEnabled(nextEnabled);
    if (nextEnabled) {
      if (learningStatus === 'not_started' || learningStatus === 'paused') {
        setLearningStatus('learning');
      }
      if (enabledLibraries.length === 0) {
        setEnabledLibraries(['python_foundation']);
      }
    } else {
      setLearningStatus('not_started');
    }
  };

  const toggleLibrary = (libId: string) => {
    setEnabledLibraries((prev) => (prev.includes(libId) ? prev.filter((x) => x !== libId) : [...prev, libId]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!batchId) return;
    setSaving(true);
    try {
      await apiRequest(`/admin/batches/${batchId}/analytics-access`, {
        method: 'PUT',
        body: JSON.stringify({
          is_enabled: isEnabled,
          learning_status: learningStatus,
          enabled_libraries: isEnabled ? enabledLibraries : [],
        }),
      });
      showToast(
        isEnabled ? `Data Analytics enabled for ${batchName || 'batch'}.` : `Data Analytics disabled for ${batchName || 'batch'}.`,
        'success',
      );
      onSaved();
      onClose();
    } catch (err: any) {
      showToast(err.message || 'Failed to save learning access', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleStudentOverride = async (studentId: string, mode: 'inherit' | 'grant' | 'restrict') => {
    if (!batchId) return;
    setUpdatingStudentId(studentId);
    try {
      await apiRequest(`/admin/analytics/students/${studentId}/access`, {
        method: 'PUT',
        body: JSON.stringify({
          override_mode: mode,
          enabled_libraries: mode === 'grant' ? (enabledLibraries.length ? enabledLibraries : ['python_foundation', 'numpy']) : undefined,
        }),
      });
      await loadBatchAccess(batchId);
      onSaved();
      showToast('Student access override updated.', 'success');
    } catch (err: any) {
      showToast(err.message || 'Failed to update student override', 'error');
    } finally {
      setUpdatingStudentId(null);
    }
  };

  return (
    <Modal
      open={Boolean(batchId)}
      onClose={onClose}
      title={`Learning Module Access — ${batchName || 'Batch'}`}
      size="lg"
      onSubmit={handleSave}
      footer={
        <>
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl border border-slate-300 text-sm">
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving || loading}
            className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold disabled:opacity-50"
          >
            {saving ? 'Saving...' : 'Save Learning Access'}
          </button>
        </>
      }
    >
      {loading ? (
        <LoadingSpinner label="Loading module permissions..." />
      ) : (
        <div className="space-y-5">
          {/* Enable / Disable Toggle */}
          <div className="rounded-xl border border-neutral-200 bg-neutral-50 p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <div className={`p-2 rounded-xl ${isEnabled ? 'bg-emerald-100 text-emerald-700' : 'bg-neutral-200 text-neutral-600'}`}>
                <Database className="w-5 h-5" />
              </div>
              <div>
                <div className="text-sm font-bold text-neutral-900">Data Analytics Learning &amp; Practice Tab</div>
                <p className="text-xs text-neutral-600 mt-0.5">
                  When disabled, students in this batch will not see the Data Analytics Practice tab or dashboard cards. Historical submissions are preserved safely.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => toggleEnabled(!isEnabled)}
              className={`px-4 py-2 rounded-xl text-xs font-bold transition ${
                isEnabled
                  ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                  : 'bg-neutral-800 hover:bg-neutral-900 text-white'
              }`}
            >
              {isEnabled ? 'Enabled (Click to Disable)' : 'Disabled (Click to Enable)'}
            </button>
          </div>

          {/* Learning Status + Library Toggles */}
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-bold text-neutral-700 mb-1.5">Batch Learning Status</label>
              <select
                value={learningStatus}
                onChange={(e) => setLearningStatus(e.target.value)}
                className="w-full rounded-xl border border-neutral-300 bg-white px-3 py-2 text-sm font-medium"
              >
                {STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="rounded-xl border border-orange-200 bg-orange-50/70 p-3 text-xs text-orange-950 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-orange-600 shrink-0" />
              <span>
                Only enabled libraries below (and published modules inside Data Analytics Management) become visible to this batch.
              </span>
            </div>
          </div>

          <div className="space-y-2">
            <div className="text-xs font-bold text-neutral-700">Available Modules for This Batch</div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
              {LIBRARY_CHECKBOXES.map((lib) => {
                const checked = enabledLibraries.includes(lib.id);
                return (
                  <label
                    key={lib.id}
                    className={`flex items-center gap-2 rounded-xl border px-3 py-2.5 text-xs font-semibold cursor-pointer transition ${
                      !isEnabled
                        ? 'opacity-50 border-neutral-200 bg-neutral-50 text-neutral-500'
                        : checked
                        ? 'border-orange-400 bg-orange-50 text-orange-900'
                        : 'border-neutral-200 bg-white text-neutral-700 hover:bg-neutral-50'
                    }`}
                  >
                    <input
                      type="checkbox"
                      disabled={!isEnabled}
                      checked={isEnabled && checked}
                      onChange={() => toggleLibrary(lib.id)}
                    />
                    <span>{lib.label}</span>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Individual Batch Student Overrides */}
          <div className="space-y-2 pt-2 border-t border-neutral-200">
            <div className="flex items-center justify-between">
              <div className="text-xs font-bold text-neutral-700">Individual Student Overrides ({students.length} in batch)</div>
              <span className="text-[11px] text-neutral-500">Restrict overrides batch • Grant unlocks even if batch disabled</span>
            </div>
            {students.length === 0 ? (
              <p className="text-xs text-neutral-500 rounded-xl border border-dashed border-neutral-200 p-3">
                No students assigned to this batch yet.
              </p>
            ) : (
              <div className="max-h-52 overflow-y-auto divide-y divide-neutral-100 rounded-xl border border-neutral-200">
                {students.map((st) => (
                  <div key={st.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs bg-white">
                    <div>
                      <span className="font-semibold text-neutral-900">{st.full_name}</span>{' '}
                      <span className="font-mono text-neutral-500">({st.student_code})</span>
                      <div className="mt-0.5 flex items-center gap-1.5">
                        {st.has_access ? (
                          <span className="inline-flex items-center gap-1 text-[10px] font-bold text-emerald-700">
                            <CheckCircle2 className="w-3 h-3" />
                            {st.override_mode === 'grant' ? 'Individually Granted' : 'Eligible via Batch'}
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[10px] font-bold text-rose-700">
                            <Lock className="w-3 h-3" />
                            {st.override_mode === 'restrict' ? 'Individually Restricted' : 'No Access'}
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        disabled={updatingStudentId === st.id}
                        onClick={() => handleStudentOverride(st.id, 'inherit')}
                        className={`px-2 py-1 rounded-lg text-[11px] font-semibold border ${
                          st.override_mode === 'inherit'
                            ? 'border-neutral-800 bg-neutral-900 text-white'
                            : 'border-neutral-200 text-neutral-600 hover:bg-neutral-50'
                        }`}
                      >
                        Batch Default
                      </button>
                      <button
                        type="button"
                        disabled={updatingStudentId === st.id}
                        onClick={() => handleStudentOverride(st.id, 'grant')}
                        className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold border ${
                          st.override_mode === 'grant'
                            ? 'border-emerald-600 bg-emerald-600 text-white'
                            : 'border-emerald-200 text-emerald-700 hover:bg-emerald-50'
                        }`}
                      >
                        <UserCheck className="w-3 h-3" /> Grant
                      </button>
                      <button
                        type="button"
                        disabled={updatingStudentId === st.id}
                        onClick={() => handleStudentOverride(st.id, 'restrict')}
                        className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold border ${
                          st.override_mode === 'restrict'
                            ? 'border-rose-600 bg-rose-600 text-white'
                            : 'border-rose-200 text-rose-700 hover:bg-rose-50'
                        }`}
                      >
                        <UserMinus className="w-3 h-3" /> Restrict
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
};
