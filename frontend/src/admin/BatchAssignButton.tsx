import React, { useState } from 'react';
import { UserPlus } from 'lucide-react';
import { Modal } from '../components/Modal';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';
import { Batch, Student } from '../types';

interface Props {
  batch: Batch;
  onAssigned: () => void;
}

export const BatchAssignButton: React.FC<Props> = ({ batch, onAssigned }) => {
  const { showToast } = useToast();
  const [open, setOpen] = useState(false);
  const [students, setStudents] = useState<Student[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [moveMode, setMoveMode] = useState(false);
  const [saving, setSaving] = useState(false);

  const handleOpen = async () => {
    setOpen(true);
    try {
      const list = await apiRequest<Student[]>('/admin/students');
      setStudents(Array.isArray(list) ? list : []);
      setSelectedIds(
        (Array.isArray(list) ? list : [])
          .filter((s) => (s.batches || []).some((b) => b.id === batch.id))
          .map((s) => s.id),
      );
    } catch (err: any) {
      showToast(err.message || 'Failed to load students', 'error');
    }
  };

  const toggle = (sid: string) => {
    setSelectedIds((prev) => (prev.includes(sid) ? prev.filter((id) => id !== sid) : [...prev, sid]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiRequest(`/admin/batches/${batch.id}/students`, {
        method: 'POST',
        body: JSON.stringify({ student_ids: selectedIds, move: moveMode }),
      });
      showToast(`Assigned ${selectedIds.length} students to ${batch.name}.`, 'success');
      setOpen(false);
      onAssigned();
    } catch (err: any) {
      showToast(err.message || 'Failed to assign students', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={handleOpen}
        title="Assign / Move Students"
        className="p-1.5 rounded-lg hover:bg-orange-50 text-orange-600"
      >
        <UserPlus className="w-4 h-4" />
      </button>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={`Assign Students — ${batch.name}`}
        size="lg"
        onSubmit={handleSave}
        footer={
          <>
            <button type="button" onClick={() => setOpen(false)} className="px-4 py-2 rounded-xl border border-neutral-300 text-sm">
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold disabled:opacity-50"
            >
              {saving ? 'Saving...' : `Save (${selectedIds.length} selected)`}
            </button>
          </>
        }
      >
        <label className="flex items-center gap-2 text-xs font-medium text-neutral-700 bg-orange-50 border border-orange-200 rounded-xl p-3 cursor-pointer">
          <input type="checkbox" checked={moveMode} onChange={(e) => setMoveMode(e.target.checked)} />
          Move mode: replace students&apos; other batch memberships with {batch.name}
        </label>

        <div className="max-h-72 overflow-y-auto divide-y divide-neutral-100 border border-neutral-200 rounded-xl">
          {students.length === 0 ? (
            <p className="p-4 text-xs text-neutral-500">No students available.</p>
          ) : (
            students.map((s) => (
              <label key={s.id} className="flex items-center justify-between gap-3 px-3 py-2.5 text-xs hover:bg-neutral-50 cursor-pointer">
                <div className="flex items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(s.id)}
                    onChange={() => toggle(s.id)}
                  />
                  <span className="font-semibold text-neutral-900">{s.full_name}</span>
                  <span className="font-mono text-orange-600">{s.student_code}</span>
                </div>
                <span className="text-neutral-500 truncate max-w-[160px]">
                  {(s.batches || []).map((b) => b.name).join(', ') || 'Unassigned'}
                </span>
              </label>
            ))
          )}
        </div>
      </Modal>
    </>
  );
};
