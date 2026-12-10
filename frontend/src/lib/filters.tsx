import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useFetch } from './hooks';

export interface Filters {
  date_start: string;
  date_end: string;
  categories: string[];
  regions: string[];
  products: string[];
  segments: string[];
  spending_min: string;
  spending_max: string;
  frequency_min: string;
  frequency_max: string;
  max_recency_days: string;
}

export const emptyFilters: Filters = {
  date_start: '', date_end: '', categories: [], regions: [], products: [], segments: [],
  spending_min: '', spending_max: '', frequency_min: '', frequency_max: '', max_recency_days: '',
};

interface FilterContextValue {
  filters: Filters;
  draft: Filters;
  setDraft: (value: Filters) => void;
  apply: (value?: Filters) => void;
  reset: () => void;
  activeCount: number;
  query: Record<string, any>;
  options: any;
  datasets: any[];
  datasetsLoading: boolean;
  datasetsError: string | null;
  activeDataset: any;
  refresh: () => void;
}

const FilterContext = createContext<FilterContextValue | null>(null);

export function FilterProvider({ children }: { children: React.ReactNode }) {
  const [filters, setFilters] = useState<Filters>(emptyFilters);
  const [draft, setDraft] = useState<Filters>(emptyFilters);
  const datasetsFetch = useFetch<any[]>('/api/datasets');
  const datasets = datasetsFetch.data || [];
  const activeDataset = datasets.find((item: any) => item.is_active) || null;
  const optionsFetch = useFetch<any>(activeDataset ? '/api/analytics/filters' : null);

  const query = useMemo(() => {
    const result: Record<string, any> = {};
    Object.entries(filters).forEach(([key, value]) => {
      if (Array.isArray(value)) { if (value.length) result[key] = value.join(','); }
      else if (value !== '' && value !== null && value !== undefined) result[key] = value;
    });
    return result;
  }, [filters]);

  const activeCount = useMemo(() => {
    return Object.values(filters).filter((value) => (Array.isArray(value) ? value.length > 0 : value !== '')).length;
  }, [filters]);

  const apply = (value?: Filters) => {
    const next = value || draft;
    setFilters({ ...next });
    setDraft({ ...next });
  };
  const reset = () => { setFilters(emptyFilters); setDraft(emptyFilters); };
  const refresh = useCallback(() => {
    void optionsFetch.reload();
    void datasetsFetch.reload();
  }, [optionsFetch.reload, datasetsFetch.reload]);

  useEffect(() => {
    window.addEventListener('aperture-refresh', refresh);
    return () => window.removeEventListener('aperture-refresh', refresh);
  }, [refresh]);

  return (
    <FilterContext.Provider value={{
      filters, draft, setDraft, apply, reset, activeCount, query,
      options: optionsFetch.data || {}, datasets, datasetsLoading: datasetsFetch.loading, datasetsError: datasetsFetch.error, activeDataset, refresh,
    }}>
      {children}
    </FilterContext.Provider>
  );
}

export function useFilters(): FilterContextValue {
  const value = useContext(FilterContext);
  if (!value) throw new Error('useFilters must be used inside FilterProvider');
  return value;
}

export function applyFiltersToUrl(query: Record<string, any>): string {
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => params.set(key, String(value)));
  const text = params.toString();
  return text ? `?${text}` : '';
}
