import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api';

export function useFetch<T = any>(path: string | null, params?: Record<string, any>) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [error, setError] = useState<string | null>(null);
  const key = JSON.stringify(params ?? {});
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const reload = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    setError(null);
    try {
      const result = await api.get<T>(path, JSON.parse(key));
      if (mounted.current) setData(result);
    } catch (err: any) {
      if (mounted.current) setError(api.message(err));
    } finally {
      if (mounted.current) setLoading(false);
    }
  }, [path, key]);

  useEffect(() => { void reload(); }, [reload]);

  return { data, loading, error, reload, setData };
}

export function usePolling(path: string | null, intervalMs = 1500, enabled = true) {
  const result = useFetch<any>(path);
  useEffect(() => {
    if (!path || !enabled) return;
    const timer = window.setInterval(() => void result.reload(), intervalMs);
    return () => window.clearInterval(timer);
  }, [path, intervalMs, enabled, result.reload]);
  return result;
}
