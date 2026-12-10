import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowDown, ArrowUp, CheckCircle2, ChevronLeft, ChevronRight, Database, FileSpreadsheet, Info, Search, UploadCloud, X } from 'lucide-react';
import { api } from '../lib/api';

export function Card({ title, subtitle, actions, children, className = '', bodyClass = '' }: {
  title?: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode;
  children: React.ReactNode; className?: string; bodyClass?: string;
}) {
  return (
    <section className={`card min-w-0 animate-fade ${className}`}>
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
    <div className="card min-w-0 animate-fade p-5 hover:shadow-md">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-muted">{label}</span>
        {Icon && <span className={`rounded-lg p-2 ${tones[tone]}`}><Icon size={16} /></span>}
      </div>
      <div className="mt-3 text-2xl font-semibold tracking-tight text-ink tabular-nums">{value}</div>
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
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-line bg-slate-50/70 px-6 py-12 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-white text-slate-400 shadow-soft">
        <Info size={20} />
      </div>
      <p className="text-sm font-semibold text-ink">{title}</p>
      {message && <p className="mt-1.5 max-w-md text-xs leading-relaxed text-muted">{message}</p>}
      {action && <div className="mt-4 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}

export function NoDatasetState({ onImported }: { onImported?: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  const loadDemo = async () => {
    setBusy(true);
    try {
      await api.post('/datasets/demo/import');
      toast.notify('UCI Online Retail dataset loaded and activated.', 'success');
      onImported?.();
    } catch (err: any) {
      toast.notify(api.message(err), 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
        <Database size={24} />
      </div>
      <h3 className="text-base font-semibold text-ink">No active dataset</h3>
      <p className="mt-1.5 max-w-md text-xs leading-relaxed text-muted">
        Upload a CSV or Excel transaction file, or load the built-in UCI Online Retail dataset to populate dashboards, customer analytics, and segmentation.
      </p>
      <div className="mt-5 flex flex-wrap justify-center gap-2.5">
        <button className="btn-primary" disabled={busy} onClick={loadDemo}>
          <Database size={15} /> {busy ? 'Loading UCI dataset…' : 'Load UCI reference dataset'}
        </button>
        <Link className="btn-secondary" to="/datasets">
          <UploadCloud size={15} /> Upload dataset
        </Link>
      </div>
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

  useEffect(() => {
    setPage(0);
  }, [rows]);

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
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="relative min-w-[200px] max-w-xs flex-1">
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
          <div key={toast.id} className={`animate-fade flex items-start gap-2 rounded-xl border bg-white/95 p-3.5 text-sm shadow-lg backdrop-blur-md ${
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
    <div className="fixed inset-0 z-[90] flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[2px]" role="dialog" aria-modal="true">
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

function formatFileSize(bytes: number): string {
  if (!bytes) return '0 bytes';
  if (bytes >= 1048576) return `${(bytes / 1048576).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} bytes`;
}

export function FileDropzone({
  file,
  onFileChange,
  accept = ['.csv', '.xlsx', '.xls'],
  maxSizeMb = 100,
  title = 'Choose or drop a file',
  hint,
  disabled = false,
  progress = null,
  error,
}: {
  file: File | null;
  onFileChange: (file: File | null) => void;
  accept?: string[];
  maxSizeMb?: number;
  title?: string;
  hint?: string;
  disabled?: boolean;
  progress?: number | null;
  error?: string | null;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    if (!file && inputRef.current) {
      inputRef.current.value = '';
    }
  }, [file]);

  const validateAndSet = (candidate: File | null) => {
    if (!candidate) {
      setValidationError(null);
      onFileChange(null);
      return;
    }
    const lowerName = candidate.name.toLowerCase();
    const validExt = accept.some((ext) => lowerName.endsWith(ext.toLowerCase()));
    if (!validExt) {
      setValidationError(`Unsupported file type. Choose ${accept.join(', ').toUpperCase().replace(/\./g, '')}.`);
      if (inputRef.current) inputRef.current.value = '';
      onFileChange(null);
      return;
    }
    if (candidate.size <= 0) {
      setValidationError('The selected file is empty (0 bytes).');
      if (inputRef.current) inputRef.current.value = '';
      onFileChange(null);
      return;
    }
    if (candidate.size > maxSizeMb * 1024 * 1024) {
      setValidationError(`File is ${formatFileSize(candidate.size)}. Maximum allowed size is ${maxSizeMb} MB.`);
      if (inputRef.current) inputRef.current.value = '';
      onFileChange(null);
      return;
    }
    setValidationError(null);
    onFileChange(candidate);
  };

  const clearSelection = (event?: React.MouseEvent) => {
    event?.stopPropagation();
    setValidationError(null);
    if (inputRef.current) inputRef.current.value = '';
    onFileChange(null);
  };

  const shownError = validationError || error;

  return (
    <div>
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-label={title}
        aria-disabled={disabled}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={(event) => {
          if (!disabled && (event.key === 'Enter' || event.key === ' ')) {
            event.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragEnter={(event) => {
          event.preventDefault();
          event.stopPropagation();
          if (!disabled) setDragging(true);
        }}
        onDragOver={(event) => {
          event.preventDefault();
          event.stopPropagation();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setDragging(false);
        }}
        onDrop={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setDragging(false);
          if (!disabled) validateAndSet(event.dataTransfer.files?.[0] || null);
        }}
        className={`rounded-lg border-2 border-dashed p-5 text-center transition ${
          disabled ? 'cursor-not-allowed opacity-70' : 'cursor-pointer'
        } ${
          dragging
            ? 'border-brand-500 bg-brand-50/70'
            : shownError
              ? 'border-red-300 bg-red-50/40'
              : 'border-line bg-slate-50/70 hover:border-brand-300 hover:bg-slate-50'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept={accept.join(',')}
          disabled={disabled}
          className="sr-only"
          onChange={(event) => validateAndSet(event.target.files?.[0] || null)}
        />
        <UploadCloud size={26} className={`mx-auto ${dragging ? 'text-brand-600' : 'text-brand-500'}`} />
        <p className="mt-2 text-sm font-medium text-ink">{dragging ? 'Drop file here' : title}</p>
        {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
        <span className="btn-secondary mt-3 px-3 py-1.5 text-xs">Browse files</span>

        {file && (
          <div
            className="mt-4 flex items-center justify-between gap-2 rounded-lg border border-brand-100 bg-white px-3 py-2 text-left"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex min-w-0 items-center gap-2">
              <FileSpreadsheet size={15} className="shrink-0 text-brand-600" />
              <div className="min-w-0">
                <div className="truncate text-xs font-medium text-ink">{file.name}</div>
                <div className="text-[11px] text-muted">{formatFileSize(file.size)}</div>
              </div>
            </div>
            {!disabled && (
              <button
                type="button"
                className="rounded p-1 text-muted hover:bg-slate-100 hover:text-ink"
                onClick={clearSelection}
                aria-label="Remove selected file"
              >
                <X size={14} />
              </button>
            )}
          </div>
        )}
      </div>

      {progress !== null && (
        <div className="mt-3">
          <Progress value={progress} label={progress >= 100 ? 'Processing file on server…' : 'Uploading file…'} />
        </div>
      )}

      {shownError && (
        <div role="alert" className="mt-3 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-700">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          <span>{shownError}</span>
        </div>
      )}
    </div>
  );
}
