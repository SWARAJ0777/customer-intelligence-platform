import React, { createContext, useContext, useMemo, useState } from 'react';
import { AlertTriangle, ArrowDown, ArrowUp, CheckCircle2, ChevronLeft, ChevronRight, Info, Search, X } from 'lucide-react';

export function Card({ title, subtitle, actions, children, className = '', bodyClass = '' }: {
  title?: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode;
  children: React.ReactNode; className?: string; bodyClass?: string;
}) {
  return (
    <section className={`card animate-fade ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            {title && <h3 className="text-[15px] font-semibold text-ink">{title}</h3>}
            {subtitle && <p className="mt-1 text-xs leading-relaxed text-muted">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={`p-5 ${bodyClass}`}>{children}</div>
    </section>
  );
}

export function KpiCard({ label, value, hint, icon: Icon, tone = 'brand' }: {
  label: string; value: React.ReactNode; hint?: string; icon?: React.ElementType; tone?: 'brand' | 'teal' | 'amber' | 'slate';
}) {
  const tones = {
    brand: 'bg-brand-50 text-brand-600',
    teal: 'bg-teal-500/10 text-teal-600',
    amber: 'bg-amber-50 text-amber-600',
    slate: 'bg-slate-100 text-slate-600',
  };
  return (
    <div className="card animate-fade p-5">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-muted">{label}</span>
        {Icon && <span className={`rounded-lg p-2 ${tones[tone]}`}><Icon size={16} /></span>}
      </div>
      <div className="mt-3 text-2xl font-semibold tracking-tight text-ink">{value}</div>
      {hint && <div className="mt-1.5 text-[11px] text-muted">{hint}</div>}
    </div>
  );
}

export function Badge({ children, tone = 'slate' }: { children: React.ReactNode; tone?: 'brand' | 'teal' | 'green' | 'amber' | 'red' | 'slate' }) {
  const tones = {
    brand: 'bg-brand-50 text-brand-700 border-brand-100',
    teal: 'bg-teal-500/10 text-teal-600 border-teal-500/20',
    green: 'bg-emerald-50 text-emerald-700 border-emerald-100',
    amber: 'bg-amber-50 text-amber-700 border-amber-100',
    red: 'bg-red-50 text-red-700 border-red-100',
    slate: 'bg-slate-50 text-slate-600 border-line',
  };
  return <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${tones[tone]}`}>{children}</span>;
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3" role="status" aria-label="Loading">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="h-4 animate-pulse rounded bg-slate-100" style={{ width: `${90 - index * 9}%` }} />
      ))}
    </div>
  );
}

export function EmptyState({ title = 'Nothing to show', message, action }: { title?: string; message?: string; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-line bg-slate-50/60 px-6 py-10 text-center">
      <Info size={22} className="mb-3 text-slate-400" />
      <p className="text-sm font-semibold text-ink">{title}</p>
      {message && <p className="mt-1 max-w-md text-xs leading-relaxed text-muted">{message}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-red-100 bg-red-50 p-4 text-sm text-red-700">
      <AlertTriangle size={18} className="mt-0.5 shrink-0" />
      <div className="flex-1">
        <p className="font-semibold">Unable to load this section</p>
        <p className="mt-1 text-xs">{message}</p>
      </div>
      {retry && <button className="btn-secondary" onClick={retry}>Retry</button>}
    </div>
  );
}

type Column = { key: string; label: string; render?: (row: any) => React.ReactNode; sortable?: boolean };

export function DataTable({ columns, rows, pageSize = 10, searchKeys = [], emptyMessage = 'No rows available.' }: {
  columns: Column[]; rows: any[]; pageSize?: number; searchKeys?: string[]; emptyMessage?: string;
}) {
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(0);
  const [sort, setSort] = useState<{ key: string; asc: boolean } | null>(null);

  const filtered = useMemo(() => {
    let result = rows || [];
    if (search && searchKeys.length) {
      const needle = search.toLowerCase();
      result = result.filter((row) => searchKeys.some((key) => String(row[key] ?? '').toLowerCase().includes(needle)));
    }
    if (sort) {
      result = [...result].sort((a, b) => {
        const av = a[sort.key]; const bv = b[sort.key];
        if (av === bv) return 0;
        if (av === null || av === undefined) return 1;
        if (bv === null || bv === undefined) return -1;
        const comparison = typeof av === 'number' && typeof bv === 'number' ? av - bv : String(av).localeCompare(String(bv));
        return sort.asc ? comparison : -comparison;
      });
    }
    return result;
  }, [rows, search, sort, searchKeys]);

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pages - 1);
  const visible = filtered.slice(current * pageSize, (current + 1) * pageSize);
  const toggleSort = (key: string) => setSort((previous) => ({ key, asc: previous?.key === key ? !previous.asc : false }));

  return (
    <div>
      {searchKeys.length > 0 && (
        <div className="mb-3 flex items-center gap-2">
          <div className="relative max-w-xs flex-1">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Search…" value={search} onChange={(event) => { setSearch(event.target.value); setPage(0); }} />
          </div>
          <span className="text-xs text-muted">{filtered.length.toLocaleString()} rows</span>
        </div>
      )}
      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full min-w-[540px] border-collapse">
          <thead><tr>
            {columns.map((column) => (
              <th key={column.key} className="table-head">
                <button
                  className="inline-flex items-center gap-1 hover:text-ink disabled:cursor-default"
                  disabled={column.sortable === false}
                  onClick={() => column.sortable !== false && toggleSort(column.key)}
                >
                  {column.label}
                  {sort?.key === column.key && (sort.asc ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}
                </button>
              </th>
            ))}
          </tr></thead>
          <tbody>
            {visible.length === 0 && <tr><td className="table-cell text-center text-muted" colSpan={columns.length}>{emptyMessage}</td></tr>}
            {visible.map((row, index) => (
              <tr key={index} className="transition hover:bg-slate-50/70">
                {columns.map((column) => <td key={column.key} className="table-cell">{column.render ? column.render(row) : (row[column.key] ?? '—')}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {filtered.length > pageSize && (
        <div className="mt-3 flex items-center justify-between text-xs text-muted">
          <span>Page {current + 1} of {pages}</span>
          <div className="flex gap-2">
            <button className="btn-secondary px-2 py-1" disabled={current === 0} onClick={() => setPage(current - 1)} aria-label="Previous page"><ChevronLeft size={15} /></button>
            <button className="btn-secondary px-2 py-1" disabled={current >= pages - 1} onClick={() => setPage(current + 1)} aria-label="Next page"><ChevronRight size={15} /></button>
          </div>
        </div>
      )}
    </div>
  );
}

type Toast = { id: number; message: string; tone: 'success' | 'error' | 'info' };
const ToastContext = createContext<{ notify: (message: string, tone?: Toast['tone']) => void }>({ notify: () => {} });

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const notify = (message: string, tone: Toast['tone'] = 'info') => {
    const id = Date.now() + Math.random();
    setToasts((current) => [...current, { id, message, tone }]);
    window.setTimeout(() => setToasts((current) => current.filter((item) => item.id !== id)), 4500);
  };
  return (
    <ToastContext.Provider value={{ notify }}>
      {children}
      <div className="fixed right-5 top-5 z-[100] flex w-[min(92vw,360px)] flex-col gap-2" role="status" aria-live="polite">
        {toasts.map((toast) => (
          <div key={toast.id} className={`animate-fade flex items-start gap-2 rounded-lg border bg-white p-3 text-sm shadow-lg ${
            toast.tone === 'error' ? 'border-red-200 text-red-700' : toast.tone === 'success' ? 'border-emerald-200 text-emerald-700' : 'border-line text-ink'}`}>
            {toast.tone === 'success' ? <CheckCircle2 size={17} className="mt-0.5 shrink-0" /> : <Info size={17} className="mt-0.5 shrink-0" />}
            <span className="flex-1">{toast.message}</span>
            <button onClick={() => setToasts((current) => current.filter((item) => item.id !== toast.id))} aria-label="Dismiss"><X size={15} /></button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

export function ConfirmDialog({ open, title, message, confirmLabel = 'Confirm', danger = false, onConfirm, onCancel }: {
  open: boolean; title: string; message: string; confirmLabel?: string; danger?: boolean;
  onConfirm: () => void; onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center bg-slate-900/40 p-4" role="dialog" aria-modal="true">
      <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-2xl">
        <h3 className="text-base font-semibold text-ink">{title}</h3>
        <p className="mt-2 text-sm leading-relaxed text-muted">{message}</p>
        <div className="mt-6 flex justify-end gap-2">
          <button className="btn-secondary" onClick={onCancel}>Cancel</button>
          <button className={danger ? 'btn bg-red-600 text-white hover:bg-red-700' : 'btn-primary'} onClick={onConfirm}>{confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}

export function Progress({ value, label }: { value: number; label?: string }) {
  return (
    <div>
      <div className="mb-1.5 flex justify-between text-xs text-muted"><span>{label || 'Progress'}</span><span>{Math.round(value)}%</span></div>
      <div className="h-2 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full bg-brand-600 transition-all duration-300" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
      </div>
    </div>
  );
}
