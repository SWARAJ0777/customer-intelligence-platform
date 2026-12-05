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

export const api = {
  get: <T = any>(path: string, params?: Record<string, any>): Promise<T> =>
    client.get(pathOf(path), { params }).then((response) => response.data),
  post: <T = any>(path: string, body?: any, config?: any): Promise<T> =>
    client.post(pathOf(path), body, config).then((response) => response.data),
  put: <T = any>(path: string, body: any): Promise<T> =>
    client.put(pathOf(path), body).then((response) => response.data),
  delete: <T = any>(path: string): Promise<T> =>
    client.delete(pathOf(path)).then((response) => response.data),
  upload: <T = any>(path: string, file: File, extra?: Record<string, string>): Promise<T> => {
    const form = new FormData();
    form.append('file', file);
    Object.entries(extra || {}).forEach(([key, value]) => form.append(key, value));
    return client.post(pathOf(path), form, { headers: { 'Content-Type': 'multipart/form-data' } }).then((r) => r.data);
  },
  message: (error: any): string =>
    error?.response?.data?.detail || error?.message || 'Something went wrong. Please try again.',
};

export async function downloadFile(path: string, filename: string): Promise<void> {
  const token = localStorage.getItem('aperture_token');
  const response = await fetch(`/api${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) throw new Error(`Download failed (${response.status}).`);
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
