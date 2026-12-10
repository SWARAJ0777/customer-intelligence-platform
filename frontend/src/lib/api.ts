import axios from 'axios';

const client = axios.create({ baseURL: '/api', timeout: 180000 });

// Callers use explicit /api paths; strip the prefix because axios baseURL
// already supplies it. Otherwise requests become /api/api/... .
export const apiPath = (path: string): string => path.replace(/^\/api/, '') || '/';
const pathOf = apiPath;

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('aperture_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export interface UploadOptions {
  extra?: Record<string, string>;
  onProgress?: (percent: number) => void;
}

export const api = {
  get: <T = any>(path: string, params?: Record<string, any>): Promise<T> =>
    client.get(pathOf(path), { params }).then((response) => response.data),
  post: <T = any>(path: string, body?: any, config?: any): Promise<T> =>
    client.post(pathOf(path), body, config).then((response) => response.data),
  put: <T = any>(path: string, body: any): Promise<T> =>
    client.put(pathOf(path), body).then((response) => response.data),
  delete: <T = any>(path: string): Promise<T> =>
    client.delete(pathOf(path)).then((response) => response.data),
  upload: <T = any>(
    path: string,
    file: File,
    options?: Record<string, string> | UploadOptions,
  ): Promise<T> => {
    const opts: UploadOptions =
      options && ('extra' in options || 'onProgress' in options)
        ? (options as UploadOptions)
        : { extra: options as Record<string, string> | undefined };
    const form = new FormData();
    form.append('file', file);
    Object.entries(opts.extra || {}).forEach(([key, value]) => form.append(key, value));
    // Omit manual Content-Type so the browser sets multipart/form-data with the FormData boundary.
    return client
      .post(pathOf(path), form, {
        onUploadProgress: (event) => {
          if (!opts.onProgress || !event.total) return;
          opts.onProgress(Math.min(100, Math.round((event.loaded * 100) / event.total)));
        },
      })
      .then((r) => r.data);
  },
  uploadDataset: async <T = any>(
    file: File,
    onProgress?: (percent: number) => void,
  ): Promise<T> => {
    const CHUNK_SIZE = 3 * 1024 * 1024;
    if (file.size <= CHUNK_SIZE) {
      return api.upload<T>('/datasets/upload', file, { onProgress });
    }
    const uploadId = `${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
    const totalChunks = Math.ceil(file.size / CHUNK_SIZE);
    for (let index = 0; index < totalChunks; index += 1) {
      const start = index * CHUNK_SIZE;
      const end = Math.min(file.size, start + CHUNK_SIZE);
      const chunkForm = new FormData();
      chunkForm.append('upload_id', uploadId);
      chunkForm.append('chunk_index', String(index));
      chunkForm.append('chunk', file.slice(start, end), file.name);
      await client.post('/datasets/upload/chunk', chunkForm, {
        onUploadProgress: (event) => {
          if (!onProgress || !event.total) return;
          const chunkFrac = event.loaded / event.total;
          const overall = Math.min(95, Math.round(((index + chunkFrac) / totalChunks) * 95));
          onProgress(overall);
        },
      });
    }
    onProgress?.(98);
    const completeForm = new FormData();
    completeForm.append('upload_id', uploadId);
    completeForm.append('total_chunks', String(totalChunks));
    completeForm.append('filename', file.name);
    const response = await client.post<T>('/datasets/upload/complete', completeForm);
    onProgress?.(100);
    return response.data;
  },
  message: (error: any): string => {
    if (error?.response?.status === 413) {
      return 'The file exceeds the server request-size limit (413 Payload Too Large). Try a smaller file or split it.';
    }
    const detail = error?.response?.data?.detail;
    if (typeof detail === 'string' && detail.trim()) return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const parts = detail
        .map((item: any) => (typeof item === 'string' ? item : item?.msg))
        .filter((msg: any): msg is string => typeof msg === 'string' && msg.trim().length > 0);
      if (parts.length > 0) return parts.join('; ');
    }
    if (error?.code === 'ECONNABORTED') {
      return 'Request timed out. Check your connection or try a smaller file.';
    }
    if (typeof error?.message === 'string' && error.message.trim()) return error.message;
    return 'Something went wrong. Please try again.';
  },
};

export async function downloadFile(path: string, filename: string): Promise<void> {
  const token = localStorage.getItem('aperture_token');
  const response = await fetch(`/api${apiPath(path)}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    let detail = `Download failed (${response.status}).`;
    try {
      const payload = await response.json();
      if (typeof payload?.detail === 'string' && payload.detail.trim()) detail = payload.detail;
    } catch { /* ignore non-JSON error body */ }
    throw new Error(detail);
  }
  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
