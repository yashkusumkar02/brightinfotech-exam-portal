const ENV_API_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
const API_BASE = ENV_API_BASE || '/api/v1';

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export function getStoredToken(): string | null {
  return localStorage.getItem('bit_token');
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> || {}),
  };

  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch (err: any) {
    const rawMsg = err?.message || 'Network error';
    throw new ApiError(
      rawMsg === 'Failed to fetch'
        ? 'Unable to reach the backend API server. Please ensure the backend service is running and accessible.'
        : rawMsg,
      0,
    );
  }

  if (!response.ok) {
    let errData: any = null;
    try {
      errData = await response.json();
    } catch {
      errData = { detail: response.statusText };
    }
    const detail = errData?.detail;
    const msg =
      typeof detail === 'string'
        ? detail
        : detail?.error || detail?.message || `Request failed (${response.status})`;
    throw new ApiError(msg, response.status, detail);
  }

  const contentType = response.headers.get('content-type') || '';
  if (
    contentType.includes('application/pdf') ||
    contentType.includes('spreadsheetml') ||
    contentType.includes('text/csv') ||
    contentType.includes('application/octet-stream')
  ) {
    return (await response.blob()) as unknown as T;
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function downloadFileWithAuth(path: string, filename: string): Promise<void> {
  const blob = await apiRequest<Blob>(path, { method: 'GET' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const downloadPdfWithAuth = downloadFileWithAuth;
