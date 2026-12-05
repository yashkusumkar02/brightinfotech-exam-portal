import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw, ShieldCheck } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface AuditLogRow {
  id: string;
  event_type: string;
  actor_role: string;
  actor_id?: string | null;
  actor_identifier?: string | null;
  exam_id?: string | null;
  target_type?: string | null;
  target_id?: string | null;
  ip_address?: string | null;
  details?: Record<string, any>;
  created_at: string;
}

interface SecurityStatus {
  database_engine: string;
  wal_enabled: boolean;
  postgres_recommended: boolean;
  app_env: string;
  https_recommended_in_production: boolean;
  jwt_revocation_enabled: boolean;
  error_sanitization_enabled: boolean;
  cors_restricted: boolean;
  password_hash_algorithm: string;
}

export const AdminAuditLogsPage: React.FC = () => {
  const { showToast } = useToast();
  const [logs, setLogs] = useState<AuditLogRow[]>([]);
  const [secStatus, setSecStatus] = useState<SecurityStatus | null>(null);
  const [eventFilter, setEventFilter] = useState('');
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const qs = eventFilter ? `?event_type=${encodeURIComponent(eventFilter)}` : '';
      const [rows, status] = await Promise.all([
        apiRequest<AuditLogRow[]>(`/admin/audit-logs${qs}`),
        apiRequest<SecurityStatus>('/admin/system/security-status'),
      ]);
      setLogs(rows);
      setSecStatus(status);
    } catch (err: any) {
      showToast(err.message || 'Failed to load audit logs', 'error');
    } finally {
      setLoading(false);
    }
  }, [eventFilter, showToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <ShieldCheck className="w-6 h-6 text-indigo-600" /> Centralized Audit Logs &amp; Security Posture
          </h1>
          <p className="text-sm text-slate-500">
            Immutable operational &amp; security trail covering exam lifecycle changes, access codes, reports, and system status.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Filter by event type"
            value={eventFilter}
            onChange={(e) => setEventFilter(e.target.value)}
            className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs"
          >
            <option value="">All Audit Events</option>
            <option value="exam_created">exam_created</option>
            <option value="exam_updated">exam_updated</option>
            <option value="exam_published">exam_published</option>
            <option value="students_assigned">students_assigned</option>
            <option value="codes_generated">codes_generated</option>
            <option value="code_regenerated">code_regenerated</option>
            <option value="exam_archived">exam_archived</option>
            <option value="exam_restored">exam_restored</option>
            <option value="exam_deleted_permanently">exam_deleted_permanently</option>
            <option value="settings_updated">settings_updated</option>
            <option value="report_downloaded">report_downloaded</option>
            <option value="proctoring_report_viewed">proctoring_report_viewed</option>
            <option value="auth_logout">auth_logout</option>
          </select>
          <button
            onClick={loadData}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white px-3 py-2 text-xs font-semibold"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {secStatus && (
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div>
            <div className="text-slate-500">Database Engine</div>
            <div className="font-bold uppercase mt-0.5">{secStatus.database_engine}</div>
            {secStatus.postgres_recommended && (
              <div className="text-[11px] text-amber-600">Use PostgreSQL for high concurrency</div>
            )}
          </div>
          <div>
            <div className="text-slate-500">JWT Revocation</div>
            <div className="font-bold text-emerald-600 mt-0.5">
              {secStatus.jwt_revocation_enabled ? 'Server-side JTI Active' : 'Disabled'}
            </div>
          </div>
          <div>
            <div className="text-slate-500">Error Sanitization</div>
            <div className="font-bold text-emerald-600 mt-0.5">
              {secStatus.error_sanitization_enabled ? 'Sanitized 500s Active' : 'Disabled'}
            </div>
          </div>
          <div>
            <div className="text-slate-500">CORS Policy</div>
            <div className="font-bold text-emerald-600 mt-0.5">
              {secStatus.cors_restricted ? 'Explicit Origins & Headers' : 'Permissive'}
            </div>
          </div>
          <div>
            <div className="text-slate-500">Password Hashing</div>
            <div className="font-bold uppercase mt-0.5">{secStatus.password_hash_algorithm}</div>
          </div>
        </div>
      )}

      {loading ? (
        <LoadingSpinner label="Loading security & admin audit logs..." />
      ) : (
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto shadow-sm">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-left text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Action / Event</th>
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Target</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800 text-xs">
              {logs.map((row) => (
                <tr key={row.id} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-2.5 whitespace-nowrap text-slate-500">
                    {new Date(row.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-200 font-semibold font-mono text-[11px]">
                      {row.event_type}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="font-medium">{row.actor_identifier || row.actor_id || 'System'}</span>{' '}
                    <span className="text-slate-400">({row.actor_role})</span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">
                    {row.target_type ? `${row.target_type}: ${(row.target_id || '').slice(0, 8)}` : row.exam_id ? `exam: ${row.exam_id.slice(0, 8)}` : '—'}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600 dark:text-slate-300 max-w-md truncate">
                    {row.details && Object.keys(row.details).length > 0 ? JSON.stringify(row.details) : '—'}
                  </td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-400">
                    No audit log entries match this filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
