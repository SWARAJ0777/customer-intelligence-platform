import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api';

export function useFetch<T = any>(path: string | null, params?: Record<string, any>) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [error, setError] = useState<string | null>(null);
  const key = JSON.stringify(params ?? {});
  const mounted = useRef(true);
  const requestSeq = useRef(0);
  const prevPath = useRef<string | null>(path);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const reload = useCallback(async () => {
    const seq = ++requestSeq.current;
    if (!path) {
      if (mounted.current) {
        setData(null);
        setError(null);
        setLoading(false);
      }
      return;
    }
    setLoading(true);
    setError(null);
    if (prevPath.current !== path) {
      setData(null);
      prevPath.current = path;
    }
    try {
      const result = await api.get<T>(path, JSON.parse(key));
      if (mounted.current && seq === requestSeq.current) setData(result);
    } catch (err: any) {
      if (mounted.current && seq === requestSeq.current) {
        setData(null);
        setError(api.message(err));
      }
    } finally {
      if (mounted.current && seq === requestSeq.current) setLoading(false);
    }
  }, [path, key]);

  useEffect(() => { void reload(); }, [reload]);

  return { data, loading, error, reload, setData };
}
