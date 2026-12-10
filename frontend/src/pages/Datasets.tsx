import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Database, Download, FileSpreadsheet, Info, Play, Trash2 } from 'lucide-react';
import { api, downloadFile } from '../lib/api';
import { useFilters } from '../lib/filters';
import { useFetch } from '../lib/hooks';
import { Badge, Card, ConfirmDialog, DataTable, EmptyState, ErrorState, FileDropzone, Loading, useToast } from '../components/ui';
import { dateLabel, money, number, percent } from '../lib/format';

const FIELDS = [
  { key: 'order_id', label: 'Order / transaction ID', required: false },
  { key: 'order_date', label: 'Order date', required: false },
  { key: 'sales', label: 'Sales / revenue', required: false },
  { key: 'quantity', label: 'Quantity', required: false },
  { key: 'unit_price', label: 'Unit price', required: false },
  { key: 'profit', label: 'Profit', required: false },
  { key: 'discount', label: 'Discount', required: false },
  { key: 'product', label: 'Product', required: false },
  { key: 'category', label: 'Category', required: false },
  { key: 'region', label: 'Region / country', required: false },
  { key: 'customer', label: 'Customer ID', required: false },
];

export default function Datasets() {
  const toast = useToast();
  const { datasets, refresh } = useFilters();
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [stageText, setStageText] = useState<string | null>(null);
  const [autoResult, setAutoResult] = useState<any>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const [excludeCancellations, setExcludeCancellations] = useState(true);
  const [dropDuplicates, setDropDuplicates] = useState(false);
  const [dateFormat, setDateFormat] = useState<'auto' | 'mdy' | 'dmy'>('auto');
  const [confirmDelete, setConfirmDelete] = useState<number | null>(null);

  const detail = useFetch<any>(selectedId ? `/datasets/${selectedId}` : null);
  const previewPath = selectedId && detail.data?.status === 'ready' ? `/datasets/${selectedId}/preview` : null;
  const preview = useFetch<any>(previewPath, { limit: 10 });

  useEffect(() => {
    if (detail.data) setMapping(detail.data.mapping || {});
  }, [detail.data]);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    setUploadError(null);
    setAutoResult(null);
    setUploadProgress(0);
    setStageText('Uploading file…');
    try {
      const result = await api.uploadDataset(file, (pct) => setUploadProgress(pct));
      setStageText('Scanning schema, cleaning data & selecting ML model…');
      const analyzed = await api.post(`/datasets/${result.id}/auto-analyze`);
      refresh();
      if (selectedId === result.id) void detail.reload();
      else setSelectedId(result.id);
      setFile(null);

      if (analyzed.status === 'complete') {
        setAutoResult(analyzed);
        toast.notify(
          analyzed.model
            ? `Analyzed ${analyzed.dataset.row_count.toLocaleString()} rows with ${analyzed.model.algorithm} (${analyzed.model.cluster_count} segments).`
            : `Prepared ${analyzed.dataset.row_count.toLocaleString()} rows and computed analytics.`,
          'success',
        );
      } else {
        toast.notify('Uploaded file. Please review the required column mapping below.', 'info');
      }
    } catch (error: any) {
      const msg = api.message(error);
      setUploadError(msg);
      toast.notify(msg, 'error');
    } finally {
      setBusy(false);
      setStageText(null);
      setUploadProgress(null);
    }
  };

  const importDemo = async () => {
    setBusy(true);
    setUploadError(null);
    try {
      const result = await api.post('/datasets/demo/import');
      toast.notify(
        result.is_active
          ? 'UCI Online Retail dataset loaded, cleaned, and activated.'
          : 'UCI Online Retail dataset loaded and cleaned.',
        'success',
      );
      refresh();
      if (selectedId === result.id) void detail.reload();
      else setSelectedId(result.id);
    } catch (error: any) {
      toast.notify(api.message(error), 'error');
    } finally {
      setBusy(false);
    }
  };

  const clean = async () => {
    if (!selectedId) return;
    setBusy(true);
    try {
      const result = await api.post(`/datasets/${selectedId}/clean`, {
        mapping,
        date_format: dateFormat,
        drop_duplicates: dropDuplicates,
        exclude_cancellations: excludeCancellations,
      });
      toast.notify(
        result.is_active
          ? `Prepared ${result.row_count.toLocaleString()} valid transactions and activated dataset.`
          : `Prepared ${result.row_count.toLocaleString()} valid transactions.`,
        'success',
      );
      refresh();
      await detail.reload();
      if (detail.data?.status === 'ready') void preview.reload();
    } catch (error: any) {
      toast.notify(api.message(error), 'error');
    } finally {
      setBusy(false);
    }
  };

  const activate = async (datasetId: number) => {
    try {
      await api.post(`/datasets/${datasetId}/activate`);
      toast.notify('Dataset activated. All dashboards now use this data.', 'success');
      refresh();
      if (selectedId === datasetId) void detail.reload();
    } catch (error: any) {
      toast.notify(api.message(error), 'error');
    }
  };

  const handleDownload = async (dataset: any) => {
    try {
      await downloadFile(`/datasets/${dataset.id}/download`, dataset.original_filename);
    } catch (error: any) {
      toast.notify(api.message(error), 'error');
    }
  };

  const remove = async (id: number) => {
    try {
      await api.delete(`/datasets/${id}`);
      toast.notify('Dataset and its derived records were deleted.', 'success');
      if (selectedId === id) setSelectedId(null);
      refresh();
    } catch (error: any) {
      toast.notify(api.message(error), 'error');
    } finally {
      setConfirmDelete(null);
    }
  };

  const current = detail.data;
  const sourceColumns: string[] = current?.profile?.columns?.map((column: any) => column.name) || [];
  const rawRows = current?.profile?.raw_preview || [];
  const rawColumns = rawRows.length ? Object.keys(rawRows[0]) : [];
  const mappingWarnings: string[] = current?.profile?.auto_mapping_warnings || [];
  const mappingErrors: string[] = current?.profile?.auto_mapping_errors || [];
  const hasRevenueMapping = Boolean(mapping.sales) || (Boolean(mapping.quantity) && Boolean(mapping.unit_price));

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-ink">Dataset upload & management</h2>
        <p className="mt-1 text-sm text-muted">Upload CSV or Excel transactions, map columns to analytical fields, validate and activate.</p>
      </div>

      <div className="grid min-w-0 gap-5 xl:grid-cols-3">
        <Card title="Upload a dataset" subtitle="CSV, XLSX or XLS · up to 60 MB · 2M rows">
          <FileDropzone
            file={file}
            onFileChange={(next) => {
              setFile(next);
              setUploadError(null);
            }}
            maxSizeMb={60}
            title="Choose or drop a transaction file"
            hint="Identifiers are read as text; no formulas or macros are executed."
            disabled={busy}
            progress={uploadProgress}
            error={uploadError}
          />
          <button className="btn-primary mt-4 w-full" disabled={!file || busy} onClick={upload}>
            {busy && stageText ? stageText : 'Upload & auto-analyze'}
          </button>
          <div className="mt-4 border-t border-line pt-4">
            <p className="text-xs leading-relaxed text-muted">No file handy? Import the genuine <strong>UCI Online Retail</strong> dataset (541,909 transactions, CC BY 4.0).</p>
            <button className="btn-secondary mt-3 w-full" disabled={busy} onClick={importDemo}><Database size={15} /> Import UCI reference dataset</button>
          </div>
        </Card>

        <Card title="Registered datasets" className="xl:col-span-2" subtitle="Select a dataset to inspect mapping and quality" bodyClass="p-0">
          {datasets.length === 0 ? <div className="p-5"><EmptyState title="No datasets yet" message="Upload a file or import the UCI reference dataset to begin." /></div> : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px]">
                <thead><tr>
                  <th className="table-head">Name</th><th className="table-head">Rows</th><th className="table-head">Status</th>
                  <th className="table-head">Created</th><th className="table-head text-right">Actions</th>
                </tr></thead>
                <tbody>
                  {datasets.map((dataset: any) => (
                    <tr key={dataset.id} className={`cursor-pointer transition hover:bg-slate-50 ${selectedId === dataset.id ? 'bg-brand-50/60' : ''}`} onClick={() => setSelectedId(dataset.id)}>
                      <td className="table-cell"><div className="flex items-center gap-2"><FileSpreadsheet size={15} className="shrink-0 text-brand-600" /><div><div className="font-medium">{dataset.name}</div><div className="text-[11px] text-muted">{dataset.original_filename}</div></div></div></td>
                      <td className="table-cell">{dataset.row_count.toLocaleString()}</td>
                      <td className="table-cell"><div className="flex flex-wrap gap-1"><Badge tone={dataset.status === 'ready' ? 'green' : 'amber'}>{dataset.status}</Badge>{dataset.is_active && <Badge tone="brand">active</Badge>}</div></td>
                      <td className="table-cell text-xs text-muted">{dateLabel(dataset.created_at)}</td>
                      <td className="table-cell text-right" onClick={(event) => event.stopPropagation()}>
                        <div className="flex justify-end gap-1">
                          <button className="btn-ghost p-1.5" title="Download original" aria-label={`Download ${dataset.name}`} onClick={() => handleDownload(dataset)}><Download size={15} /></button>
                          {!dataset.is_active && dataset.status === 'ready' && (
                            <button className="btn-ghost p-1.5 text-brand-600" title="Activate dataset" aria-label={`Activate ${dataset.name}`} onClick={() => activate(dataset.id)}>
                              <Play size={15} />
                            </button>
                          )}
                          <button className="btn-ghost p-1.5 text-red-500" title="Delete dataset" aria-label={`Delete ${dataset.name}`} onClick={() => setConfirmDelete(dataset.id)}><Trash2 size={15} /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      {detail.loading && <Card><Loading rows={5} /></Card>}
      {detail.error && <ErrorState message={detail.error} retry={detail.reload} />}

      {autoResult?.status === 'complete' && (
        <Card
          title="Automatic analysis results"
          subtitle={`${autoResult.dataset?.name} · ${autoResult.model ? `Active model: ${autoResult.model.algorithm} (${autoResult.model.version})` : 'Transaction & revenue summary'}`}
          actions={
            <div className="flex flex-wrap gap-2">
              <Link className="btn-secondary px-3 py-1.5 text-xs" to="/">Executive Overview →</Link>
              <Link className="btn-secondary px-3 py-1.5 text-xs" to="/predictive">Predictive AI →</Link>
              <Link className="btn-primary px-3 py-1.5 text-xs" to="/reports">Export Reports →</Link>
            </div>
          }
        >
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] text-muted">Total revenue</div>
              <div className="mt-1 text-lg font-semibold text-ink tabular-nums">{money(autoResult.kpis?.total_revenue, autoResult.kpis?.currency)}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] text-muted">Customers</div>
              <div className="mt-1 text-lg font-semibold text-ink tabular-nums">{number(autoResult.kpis?.total_customers)}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] text-muted">Discovered segments</div>
              <div className="mt-1 text-lg font-semibold text-ink tabular-nums">{autoResult.model ? autoResult.model.cluster_count : number(autoResult.kpis?.total_segments)}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-[11px] text-muted">Repeat customer rate</div>
              <div className="mt-1 text-lg font-semibold text-ink tabular-nums">{percent(autoResult.kpis?.repeat_customer_rate)}</div>
            </div>
          </div>

          {autoResult.insights?.length > 0 && (
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              {autoResult.insights.slice(0, 4).map((item: any) => (
                <div key={item.key} className="rounded-lg border border-line bg-slate-50/60 p-3">
                  <div className="text-xs font-semibold text-ink">{item.title}</div>
                  <p className="mt-1 text-[11px] leading-relaxed text-muted">{item.evidence}</p>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {current && (
        <>
          <Card
            title="Column mapping"
            subtitle="Map source columns to the fields used by analytics and machine learning"
            actions={
              <div className="flex flex-wrap gap-2">
                <button className="btn-secondary" disabled={busy} onClick={() => setMapping(current.mapping || {})}>Reset mapping</button>
                {current.status === 'ready' && !current.is_active && (
                  <button className="btn-secondary" disabled={busy} onClick={() => activate(current.id)}><Play size={15} /> Activate</button>
                )}
                <button className="btn-primary" disabled={busy || !hasRevenueMapping} onClick={clean}><CheckCircle2 size={15} /> {busy ? 'Preparing…' : 'Validate & prepare'}</button>
              </div>
            }
          >
            {current.status === 'uploaded' && (
              <div className="mb-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                <Info size={15} className="mt-0.5 shrink-0" />
                <span>Next step: verify the detected columns below, then choose <strong>Validate &amp; prepare</strong> to clean and compute dataset metrics.</span>
              </div>
            )}
            {current.status === 'ready' && (
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-100 bg-emerald-50 p-3 text-xs text-emerald-700">
                <span>
                  This dataset is cleaned and {current.is_active ? 'active' : 'ready'}. Re-running validation recomputes the quality report and customer features.
                </span>
                {current.is_active && (
                  <div className="flex flex-wrap gap-2">
                    <Link className="font-semibold text-emerald-800 underline hover:text-emerald-900" to="/">View Overview →</Link>
                    <Link className="font-semibold text-emerald-800 underline hover:text-emerald-900" to="/segmentation">Train Model →</Link>
                  </div>
                )}
              </div>
            )}
            {!hasRevenueMapping && (
              <div className="mb-4 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                <AlertTriangle size={15} className="mt-0.5 shrink-0" />
                <span>Map either a <strong>Sales / revenue</strong> column, or both <strong>Quantity</strong> and <strong>Unit price</strong> so revenue can be derived.</span>
              </div>
            )}
            {mappingErrors.length > 0 && current.status === 'uploaded' && (
              <div className="mb-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                <AlertTriangle size={15} className="mt-0.5 shrink-0" />
                <div>{mappingErrors.join(' ')}</div>
              </div>
            )}

            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {FIELDS.map((field) => (
                <label key={field.key} className="block">
                  <span className="label">{field.label}{field.key === 'customer' && <span className="ml-1 text-[10px] text-slate-400">(for segmentation)</span>}</span>
                  <select className="input" value={mapping[field.key] || ''} onChange={(event) => setMapping({ ...mapping, [field.key]: event.target.value || null })}>
                    <option value="">— Not mapped —</option>
                    {sourceColumns.map((column) => <option key={column} value={column}>{column}</option>)}
                  </select>
                </label>
              ))}
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-line pt-4 text-xs text-ink">
              <label className="flex items-center gap-2">
                <input type="checkbox" className="accent-blue-600" checked={excludeCancellations} onChange={(e) => setExcludeCancellations(e.target.checked)} />
                Exclude cancellations (order IDs starting with C)
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" className="accent-blue-600" checked={dropDuplicates} onChange={(e) => setDropDuplicates(e.target.checked)} />
                Drop exact duplicate rows
              </label>
              <label className="flex items-center gap-2">
                <span className="text-muted">Date order:</span>
                <select className="input w-auto py-1 text-xs" value={dateFormat} onChange={(e) => setDateFormat(e.target.value as 'auto' | 'mdy' | 'dmy')}>
                  <option value="auto">Auto-detect</option>
                  <option value="mdy">Month-first (MM/DD)</option>
                  <option value="dmy">Day-first (DD/MM)</option>
                </select>
              </label>
            </div>

            {mappingWarnings.length > 0 && (
              <p className="mt-3 text-xs leading-relaxed text-muted">{mappingWarnings.join(' ')}</p>
            )}
            <p className="mt-2 text-xs leading-relaxed text-muted">
              Revenue can be a mapped Sales column, or derived from Quantity × Unit Price. Exact duplicate rows are reported even when retained.
            </p>
          </Card>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card title="Quality report" subtitle={current.quality?.cleaning_seconds ? `Cleaned in ${current.quality.cleaning_seconds}s` : undefined}>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {[
                  ['Rows in', current.quality?.rows_in],
                  ['Rows out', current.quality?.rows_out],
                  ['Excluded', current.quality?.excluded_records_total],
                  ['Duplicates found', current.quality?.duplicate_rows_found],
                ].map(([label, value]) => (
                  <div key={String(label)} className="rounded-lg bg-slate-50 p-3"><div className="text-[11px] text-muted">{label}</div><div className="mt-1 text-lg font-semibold text-ink">{Number(value || 0).toLocaleString()}</div></div>
                ))}
              </div>
              <ul className="mt-4 space-y-1.5 text-xs leading-relaxed text-muted">
                {(current.quality?.notes || []).map((note: string, index: number) => <li key={index} className="flex gap-2"><span className="text-brand-500">•</span>{note}</li>)}
                {!current.quality?.notes?.length && <li>No cleaning notes recorded yet.</li>}
              </ul>
            </Card>
            <Card title="Raw data preview" subtitle="First rows exactly as uploaded" bodyClass="p-0">
              {rawRows.length ? (
                <div className="max-h-[330px] overflow-auto p-4">
                  <DataTable columns={rawColumns.map((column) => ({ key: column, label: column }))} rows={rawRows} pageSize={6} searchKeys={[]} />
                </div>
              ) : <div className="p-5"><EmptyState title="No preview available" /></div>}
            </Card>
          </div>

          {current.status === 'ready' && preview.loading && <Card><Loading rows={4} /></Card>}
          {current.status === 'ready' && preview.error && <ErrorState message={preview.error} retry={preview.reload} />}
          {current.status === 'ready' && preview.data && (
            <Card title="Cleaned dataset preview" subtitle={`${preview.data.total.toLocaleString()} validated transactions`} bodyClass="p-0">
              <div className="max-h-[380px] overflow-auto p-4">
                <DataTable columns={(preview.data.columns || []).map((column: string) => ({ key: column, label: column }))} rows={preview.data.rows} pageSize={10} searchKeys={preview.data.columns || []} />
              </div>
            </Card>
          )}
        </>
      )}

      <ConfirmDialog open={confirmDelete !== null} title="Delete this dataset?" danger confirmLabel="Delete dataset"
        message="This permanently removes the uploaded file, cleaned table, customer assignments and related jobs. This action cannot be undone."
        onCancel={() => setConfirmDelete(null)} onConfirm={() => confirmDelete && remove(confirmDelete)} />
    </div>
  );
}
