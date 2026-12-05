import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Cpu,
  Eye,
  EyeOff,
  KeyRound,
  RefreshCw,
  Save,
  Settings,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  XCircle,
} from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface AIProviderConfigItem {
  id: number;
  provider: string;
  display_name: string;
  is_enabled: boolean;
  priority_order: number;
  role: 'primary' | 'fallback' | 'secondary' | string;
  model_name: string;
  base_url?: string | null;
  api_key_present: boolean;
  api_key_masked?: string | null;
  is_verified: boolean;
  connection_status: string;
  last_error?: string | null;
  last_verified_at?: string | null;
}

const DEFAULT_MODELS: Record<string, string> = {
  gemini: 'gemini-2.5-flash',
  groq: 'llama-3.3-70b-versatile',
  openai: 'gpt-4o-mini',
  openrouter: 'openai/gpt-4o-mini',
  ollama: 'llama3.2',
  grok: 'grok-3-mini',
  anthropic: 'claude-3-5-haiku-latest',
  openai_compatible: 'llama-3.3-70b-versatile',
};

const DEFAULT_BASE_URLS: Record<string, string> = {
  ollama: 'http://localhost:11434/v1',
  groq: 'https://api.groq.com/openai/v1',
  openrouter: 'https://openrouter.ai/api/v1',
  openai: 'https://api.openai.com/v1',
};

export const AdminSettingsPage: React.FC = () => {
  const { showToast } = useToast();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [settings, setSettings] = useState<any>(null);
  const [providers, setProviders] = useState<AIProviderConfigItem[]>([]);
  const [aiLogs, setAiLogs] = useState<any[]>([]);

  // Per-provider draft state for API key inputs, visibility, and action spinners
  const [keyDrafts, setKeyDrafts] = useState<Record<string, string>>({});
  const [showKeyMap, setShowKeyMap] = useState<Record<string, boolean>>({});
  const [savingProvider, setSavingProvider] = useState<string | null>(null);
  const [testingProvider, setTestingProvider] = useState<string | null>(null);
  const [providerMessages, setProviderMessages] = useState<Record<string, { ok: boolean; text: string }>>({});

  const loadSettings = useCallback(async () => {
    try {
      const [data, providerRows, logs] = await Promise.all([
        apiRequest<any>('/admin/settings'),
        apiRequest<AIProviderConfigItem[]>('/admin/ai-providers').catch(() => []),
        apiRequest<any[]>('/admin/ai-logs?limit=15').catch(() => []),
      ]);
      setSettings(data);
      const list = Array.isArray(providerRows) && providerRows.length > 0
        ? providerRows
        : Array.isArray(data?.ai_providers)
          ? data.ai_providers
          : [];
      setProviders(list);
      setAiLogs(Array.isArray(logs) ? logs : []);
    } catch (err: any) {
      showToast(err.message || 'Failed to load portal settings.', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const updateProviderField = (provider: string, patch: Partial<AIProviderConfigItem>) => {
    setProviders((prev) =>
      prev.map((row) => (row.provider === provider ? { ...row, ...patch } : row)),
    );
  };

  const handleSaveProvider = async (
    row: AIProviderConfigItem,
    overridePatch?: Partial<{ is_enabled: boolean; role: string; clear_api_key: boolean }>,
  ) => {
    setSavingProvider(row.provider);
    try {
      const keyInput = (keyDrafts[row.provider] || '').trim();
      const payload: Record<string, any> = {
        is_enabled: overridePatch?.is_enabled ?? row.is_enabled,
        priority_order: Number(row.priority_order || 1),
        role: overridePatch?.role ?? row.role,
        model_name: (row.model_name || DEFAULT_MODELS[row.provider] || '').trim(),
        base_url: row.base_url ? row.base_url.trim() : null,
      };
      if (overridePatch?.clear_api_key) {
        payload.clear_api_key = true;
      } else if (keyInput) {
        payload.api_key = keyInput;
      }

      const updated = await apiRequest<AIProviderConfigItem>(`/admin/ai-providers/${row.provider}`, {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      if (!overridePatch?.clear_api_key && keyInput) {
        setKeyDrafts((prev) => ({ ...prev, [row.provider]: '' }));
      }
      setProviderMessages((prev) => ({
        ...prev,
        [row.provider]: { ok: true, text: `${updated.display_name} configuration saved.` },
      }));
      showToast(`${updated.display_name} saved (${updated.role}).`, 'success');
      await loadSettings();
    } catch (err: any) {
      showToast(err.message || `Failed to save ${row.display_name}.`, 'error');
    } finally {
      setSavingProvider(null);
    }
  };

  const handleTestProvider = async (row: AIProviderConfigItem) => {
    setTestingProvider(row.provider);
    try {
      const pendingKey = (keyDrafts[row.provider] || '').trim();
      // Save model/base_url/key first if user entered a new key or modified fields
      if (pendingKey) {
        await apiRequest<AIProviderConfigItem>(`/admin/ai-providers/${row.provider}`, {
          method: 'PUT',
          body: JSON.stringify({
            is_enabled: row.is_enabled,
            priority_order: Number(row.priority_order || 1),
            role: row.role,
            model_name: row.model_name,
            base_url: row.base_url || null,
            api_key: pendingKey,
          }),
        });
        setKeyDrafts((prev) => ({ ...prev, [row.provider]: '' }));
      } else {
        await apiRequest<AIProviderConfigItem>(`/admin/ai-providers/${row.provider}`, {
          method: 'PUT',
          body: JSON.stringify({
            model_name: row.model_name,
            base_url: row.base_url || null,
          }),
        });
      }

      const res = await apiRequest<any>(`/admin/ai-providers/${row.provider}/test`, {
        method: 'POST',
        body: JSON.stringify({
          model_name: row.model_name,
          base_url: row.base_url || null,
        }),
      });
      const msg = `${res.message || 'Connected'} (${res.latency_ms ?? 0} ms)`;
      setProviderMessages((prev) => ({ ...prev, [row.provider]: { ok: true, text: msg } }));
      showToast(`${row.display_name}: ${msg}`, 'success');
      await loadSettings();
    } catch (err: any) {
      const msg = err.message || 'Connection test failed.';
      setProviderMessages((prev) => ({ ...prev, [row.provider]: { ok: false, text: msg } }));
      showToast(`${row.display_name}: ${msg}`, 'error');
      await loadSettings();
    } finally {
      setTestingProvider(null);
    }
  };

  const handleKeyFileUpload = async (
    e: React.ChangeEvent<HTMLInputElement>,
    provider: string,
  ) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const content = await file.text();
      let extracted = '';
      for (const line of content.split(/\r?\n/)) {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith('#')) continue;
        if (trimmed.includes('=')) {
          const val = trimmed.split('=').slice(1).join('=').trim().replace(/^["']|["']$/g, '');
          if (val.length >= 16) {
            extracted = val;
            break;
          }
        } else if (trimmed.length >= 16) {
          extracted = trimmed;
          break;
        }
      }
      if (!extracted) {
        showToast('Could not detect an API key inside this file.', 'error');
        return;
      }
      setKeyDrafts((prev) => ({ ...prev, [provider]: extracted }));
      showToast(`Loaded API key from ${file.name}. Click Save or Test Connection.`, 'info');
    } catch {
      showToast('Failed to read key file.', 'error');
    } finally {
      e.target.value = '';
    }
  };

  const handleSaveAllSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        institute_name: settings.institute_name,
        logo_url: settings.logo_url,
        support_email: settings.support_email,
        default_passing_percentage: Number(settings.default_passing_percentage),
        default_duration_minutes: Number(settings.default_duration_minutes),
        default_warning_threshold: Number(settings.default_warning_threshold || 5),
        max_ai_concurrency: Number(settings.max_ai_concurrency || 4),
        default_max_tokens_per_student: Number(settings.default_max_tokens_per_student || 8000),
        auto_release_results: settings.auto_release_results,
        default_instructions: settings.default_instructions,
        default_email_provider: 'manual',
      };
      const updated = await apiRequest<any>('/admin/settings', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setSettings(updated);
      showToast('Institute & proctoring settings saved securely.', 'success');
    } catch (err: any) {
      showToast(err.message || 'Failed to save settings.', 'error');
    } finally {
      setSaving(false);
    }
  };

  if (loading || !settings) return <LoadingSpinner label="Loading portal settings..." />;

  const primaryProvider = providers.find((p) => p.role === 'primary');
  const fallbackProvider = providers.find((p) => p.role === 'fallback');
  const enabledCount = providers.filter((p) => p.is_enabled).length;

  return (
    <div className="max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <Settings className="w-6 h-6 text-indigo-600" /> AI Providers, Institute & Proctoring Settings
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Configure encrypted multi-provider AI failover (used exclusively during admin pre-generation),
          IST scheduling defaults, and proctoring policies. Student access codes are distributed via Excel export.
        </p>
      </div>

      {/* Status Overview Strip */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 text-xs">
          <p className="text-slate-500 font-medium">Primary AI Provider</p>
          <p className="mt-1 font-bold text-slate-900 dark:text-white">
            {primaryProvider ? primaryProvider.display_name : settings.default_ai_provider}
          </p>
          <p className={`mt-0.5 font-semibold ${primaryProvider?.connection_status === 'connected' ? 'text-emerald-600' : 'text-amber-600'}`}>
            {primaryProvider?.connection_status === 'connected' ? 'Connected & Verified' : 'Configured / Unverified'}
          </p>
        </div>

        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 text-xs">
          <p className="text-slate-500 font-medium">Fallback AI Provider</p>
          <p className="mt-1 font-bold text-slate-900 dark:text-white">
            {fallbackProvider ? fallbackProvider.display_name : settings.fallback_ai_provider || 'Auto Chain'}
          </p>
          <p className={`mt-0.5 font-semibold ${fallbackProvider?.connection_status === 'connected' ? 'text-emerald-600' : 'text-slate-500'}`}>
            {fallbackProvider ? `${fallbackProvider.model_name}` : 'Enabled providers failover automatically'}
          </p>
        </div>

        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 text-xs">
          <p className="text-slate-500 font-medium">Enabled AI Providers</p>
          <p className="mt-1 font-bold text-indigo-600 dark:text-indigo-400 text-base">
            {enabledCount} Active
          </p>
          <p className="mt-0.5 text-slate-400">Zero AI calls during live exams</p>
        </div>

        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 text-xs">
          <p className="text-slate-500 font-medium">Access Code Distribution</p>
          <p className="mt-1 font-bold text-emerald-600">Excel Export Workflow</p>
          <p className="mt-0.5 text-slate-400">Timezone: {settings.timezone || 'Asia/Kolkata'} (IST)</p>
        </div>
      </div>

      {/* Multi-Provider AI Management Section */}
      <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold flex items-center gap-2 text-slate-900 dark:text-white">
              <Cpu className="w-5 h-5 text-indigo-600" /> Multi-Provider AI Engine & Failover Console
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Enable one or more providers (including local Ollama). If the primary hits rate limits (HTTP 429) or quota errors,
              pre-generation automatically fails over to the next enabled provider without losing valid questions.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {providers.map((row) => {
            const statusColor =
              row.connection_status === 'connected'
                ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                : row.connection_status === 'failed'
                  ? 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300'
                  : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300';
            const feedback = providerMessages[row.provider];
            const isLocal = row.provider === 'ollama';

            return (
              <div
                key={row.provider}
                className={`min-w-0 rounded-2xl border p-4 space-y-3 transition-colors ${
                  row.role === 'primary'
                    ? 'border-indigo-300 bg-indigo-50/30 dark:border-indigo-700 dark:bg-indigo-950/20'
                    : row.role === 'fallback'
                      ? 'border-violet-300 bg-violet-50/20 dark:border-violet-800 dark:bg-violet-950/10'
                      : 'border-slate-200 dark:border-slate-800'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm text-slate-900 dark:text-white">{row.display_name}</span>
                      {row.role === 'primary' && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-600 text-white">
                          PRIMARY
                        </span>
                      )}
                      {row.role === 'fallback' && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-violet-600 text-white">
                          FALLBACK
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] font-mono text-slate-400">{row.provider}</span>
                  </div>

                  <div className="flex items-center gap-2">
                    <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${statusColor}`}>
                      {row.connection_status === 'connected' ? (
                        <CheckCircle2 className="w-3 h-3" />
                      ) : row.connection_status === 'failed' ? (
                        <XCircle className="w-3 h-3" />
                      ) : null}
                      {row.connection_status}
                    </span>

                    <label className="inline-flex items-center gap-1.5 text-xs font-semibold cursor-pointer">
                      <input
                        type="checkbox"
                        checked={row.is_enabled}
                        onChange={(e) => {
                          const nextEnabled = e.target.checked;
                          updateProviderField(row.provider, { is_enabled: nextEnabled });
                          handleSaveProvider(row, { is_enabled: nextEnabled });
                        }}
                      />
                      Enabled
                    </label>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div>
                    <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-300">Model Name</label>
                    <input
                      aria-label={`${row.display_name} Model Name`}
                      value={row.model_name || ''}
                      onChange={(e) => updateProviderField(row.provider, { model_name: e.target.value })}
                      placeholder={DEFAULT_MODELS[row.provider] || 'model-name'}
                      className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-xs font-mono"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                      Base URL {isLocal ? '(Local Ollama)' : '(Optional)'}
                    </label>
                    <input
                      aria-label={`${row.display_name} Base URL`}
                      value={row.base_url || ''}
                      onChange={(e) => updateProviderField(row.provider, { base_url: e.target.value })}
                      placeholder={DEFAULT_BASE_URLS[row.provider] || 'https://...'}
                      className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-xs font-mono"
                    />
                  </div>
                </div>

                <div>
                  <label className="text-[11px] font-semibold text-slate-600 dark:text-slate-300 flex items-center justify-between">
                    <span>
                      <KeyRound className="w-3 h-3 inline mr-1" />
                      {isLocal ? 'API Key (Optional for local Ollama)' : 'Encrypted API Key'}
                    </span>
                    {row.api_key_masked && (
                      <span className="font-mono text-[10px] text-emerald-600 dark:text-emerald-400">
                        Saved: {row.api_key_masked}
                      </span>
                    )}
                  </label>
                  <div className="mt-1 flex items-center gap-2 min-w-0">
                    <div className="relative flex-1 min-w-0">
                      <input
                        aria-label={`${row.display_name} API Key`}
                        type={showKeyMap[row.provider] ? 'text' : 'password'}
                        value={keyDrafts[row.provider] || ''}
                        onChange={(e) => setKeyDrafts((prev) => ({ ...prev, [row.provider]: e.target.value }))}
                        placeholder={row.api_key_present ? 'Enter new key to replace saved key' : isLocal ? 'Optional for local Ollama' : 'Paste API key'}
                        className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 pr-8 text-xs font-mono"
                      />
                      <button
                        type="button"
                        onClick={() => setShowKeyMap((prev) => ({ ...prev, [row.provider]: !prev[row.provider] }))}
                        className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-600"
                        title="Toggle visibility"
                      >
                        {showKeyMap[row.provider] ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                    <label
                      className="cursor-pointer rounded-xl border border-slate-200 dark:border-slate-700 px-2.5 py-1.5 text-[11px] font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 inline-flex items-center gap-1"
                      title="Load API key from local file"
                    >
                      <Upload className="w-3 h-3" /> File
                      <input
                        type="file"
                        accept=".txt,.env,.key,.json"
                        className="hidden"
                        onChange={(e) => handleKeyFileUpload(e, row.provider)}
                      />
                    </label>
                  </div>
                </div>

                {(feedback || row.last_error) && (
                  <p
                    className={`text-[11px] rounded-xl px-3 py-1.5 ${
                      feedback?.ok
                        ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300'
                        : 'bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300'
                    }`}
                  >
                    {feedback ? feedback.text : `Last error: ${row.last_error}`}
                  </p>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    disabled={savingProvider === row.provider}
                    onClick={() => handleSaveProvider(row)}
                    className="inline-flex items-center gap-1 rounded-xl bg-slate-900 dark:bg-slate-700 text-white px-3 py-1.5 text-xs font-semibold hover:bg-slate-800 disabled:opacity-50"
                  >
                    <Save className="w-3.5 h-3.5" />
                    {savingProvider === row.provider ? 'Saving...' : 'Save'}
                  </button>
                  <button
                    type="button"
                    disabled={testingProvider === row.provider}
                    onClick={() => handleTestProvider(row)}
                    className="inline-flex items-center gap-1 rounded-xl bg-indigo-600 text-white px-3 py-1.5 text-xs font-semibold hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${testingProvider === row.provider ? 'animate-spin' : ''}`} />
                    {testingProvider === row.provider ? 'Testing...' : 'Test Connection'}
                  </button>
                  {row.role !== 'primary' && (
                    <button
                      type="button"
                      disabled={savingProvider === row.provider}
                      onClick={() => handleSaveProvider(row, { role: 'primary', is_enabled: true })}
                      className="inline-flex items-center gap-1 rounded-xl border border-indigo-200 dark:border-indigo-700 text-indigo-700 dark:text-indigo-300 px-2.5 py-1.5 text-xs font-semibold hover:bg-indigo-50 dark:hover:bg-indigo-950/40"
                    >
                      <Sparkles className="w-3 h-3" /> Set Primary
                    </button>
                  )}
                  {row.role !== 'fallback' && (
                    <button
                      type="button"
                      disabled={savingProvider === row.provider}
                      onClick={() => handleSaveProvider(row, { role: 'fallback', is_enabled: true })}
                      className="inline-flex items-center gap-1 rounded-xl border border-violet-200 dark:border-violet-700 text-violet-700 dark:text-violet-300 px-2.5 py-1.5 text-xs font-semibold hover:bg-violet-50 dark:hover:bg-violet-950/40"
                    >
                      Set Fallback
                    </button>
                  )}
                  {row.api_key_present && (
                    <button
                      type="button"
                      disabled={savingProvider === row.provider}
                      onClick={() => handleSaveProvider(row, { clear_api_key: true })}
                      className="ml-auto inline-flex items-center gap-1 rounded-xl border border-rose-200 dark:border-rose-800 text-rose-600 px-2.5 py-1.5 text-xs font-semibold hover:bg-rose-50 dark:hover:bg-rose-950/40"
                    >
                      <Trash2 className="w-3 h-3" /> Clear Key
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Institute & Proctoring Defaults */}
      <form onSubmit={handleSaveAllSettings} className="space-y-6">
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-indigo-600" /> Institute & Proctoring Defaults
          </h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-semibold">Institute Name</label>
              <input
                value={settings.institute_name}
                onChange={(e) => setSettings({ ...settings, institute_name: e.target.value })}
                className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-semibold">Support Email</label>
              <input
                value={settings.support_email || ''}
                onChange={(e) => setSettings({ ...settings, support_email: e.target.value })}
                className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-semibold">Default Passing Percentage (%)</label>
              <input
                type="number"
                value={settings.default_passing_percentage}
                onChange={(e) => setSettings({ ...settings, default_passing_percentage: Number(e.target.value) })}
                className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-semibold">Default Duration (Minutes)</label>
              <input
                type="number"
                value={settings.default_duration_minutes}
                onChange={(e) => setSettings({ ...settings, default_duration_minutes: Number(e.target.value) })}
                className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-semibold">Anti-Cheating Warning Threshold</label>
              <input
                type="number"
                min={1}
                max={50}
                value={settings.default_warning_threshold || 5}
                onChange={(e) => setSettings({ ...settings, default_warning_threshold: Number(e.target.value) })}
                className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-semibold">Max Concurrent AI Requests (Queue Limit)</label>
              <input
                type="number"
                min={1}
                max={32}
                value={settings.max_ai_concurrency || 4}
                onChange={(e) => setSettings({ ...settings, max_ai_concurrency: Number(e.target.value) })}
                className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-semibold">Default Token Budget / Student</label>
              <input
                type="number"
                min={1000}
                max={100000}
                step={500}
                value={settings.default_max_tokens_per_student || 8000}
                onChange={(e) => setSettings({ ...settings, default_max_tokens_per_student: Number(e.target.value) })}
                className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-semibold">Portal Timezone</label>
              <input
                readOnly
                value="Asia/Kolkata (IST, UTC+05:30)"
                className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-sm text-slate-500"
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-semibold">Default Exam Instructions</label>
            <textarea
              rows={3}
              value={settings.default_instructions || ''}
              onChange={(e) => setSettings({ ...settings, default_instructions: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
          </div>

          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={settings.auto_release_results}
              onChange={(e) => setSettings({ ...settings, auto_release_results: e.target.checked })}
            />
            Automatically allow students to view results right after submission
          </label>

          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-xl bg-navy-800 hover:bg-navy-700 text-white px-5 py-2.5 text-sm font-semibold disabled:opacity-60"
          >
            <Save className="w-4 h-4" /> {saving ? 'Saving...' : 'Save All Settings'}
          </button>
        </div>
      </form>

      {/* AI Generation Logs */}
      <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
        <h2 className="text-base font-bold flex items-center gap-2 mb-3">
          <Activity className="w-4 h-4 text-indigo-600" /> Recent Pre-Generation AI Provider Logs
        </h2>
        {aiLogs.length === 0 ? (
          <p className="text-xs text-slate-400">No AI generation runs recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="text-left text-slate-500 border-b border-slate-100 dark:border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Provider / Model</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Questions</th>
                  <th className="py-2 pr-3">Tokens (Cost)</th>
                  <th className="py-2 pr-3">Latency</th>
                  <th className="py-2">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {aiLogs.map((lg) => (
                  <tr key={lg.id}>
                    <td className="py-2 pr-3 font-mono">{lg.provider} • {lg.model} {lg.used_fallback ? '(Fallback)' : ''}</td>
                    <td className="py-2 pr-3">
                      <span className={`px-2 py-0.5 rounded-full font-semibold ${lg.status === 'success' ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'}`}>
                        {lg.status}
                      </span>
                    </td>
                    <td className="py-2 pr-3">{lg.questions_generated}{lg.from_pool_count ? ` (${lg.from_pool_count} pool)` : ''}</td>
                    <td className="py-2 pr-3 font-mono">{lg.total_tokens ?? 0} (${Number(lg.estimated_cost_usd || 0).toFixed(4)})</td>
                    <td className="py-2 pr-3">{lg.latency_ms} ms</td>
                    <td className="py-2 text-rose-600 truncate max-w-xs">{lg.error_message || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
