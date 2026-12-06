import { useState } from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import { Card, DataTable, EmptyState, ErrorState, Loading } from '../components/ui';
import { useFetch } from '../lib/hooks';
import { useFilters } from '../lib/filters';
import { percent } from '../lib/format';

export default function Quality() {
  const { datasets, activeDataset } = useFilters();
  const [chosen, setChosen] = useState<string>('');
  const datasetId = chosen || String(activeDataset?.id || datasets[0]?.id || '');
  const selectedDataset = datasets.find((dataset: any) => String(dataset.id) === datasetId);
  const quality = useFetch<any>(datasetId ? `/datasets/${datasetId}/quality` : null);
  const preview = useFetch<any>(
    datasetId && selectedDataset?.status === 'ready' ? `/datasets/${datasetId}/preview` : null,
    { limit: 30, offset: 0 },
  );

  if (!datasetId) return <EmptyState title="No dataset available" message="Upload or import a dataset first." />;
  if (quality.loading) return <Loading rows={6} />;
  if (quality.error) return <ErrorState message={quality.error} retry={quality.reload} />;

  const report = quality.data?.report || {};
  const capabilities = quality.data?.capabilities || {};
  const profile = quality.data?.profile || {};
  const coverage = [
    ['Date coverage', report.date_coverage], ['Customer coverage', report.customer_coverage],
    ['Order ID coverage', report.order_coverage], ['Quantity coverage', report.quantity_coverage],
    ['Product coverage', report.product_coverage], ['Discount coverage', report.discount_coverage],
  ].filter(([, value]) => value !== undefined && value !== null) as [string, number][];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h2 className="text-xl font-semibold tracking-tight text-ink">Data quality & exploration</h2><p className="mt-1 text-sm text-muted">Audit every cleaning action before trusting an analysis.</p></div>
        <select className="input max-w-xs" value={datasetId} onChange={(event) => setChosen(event.target.value)}>
          {datasets.map((dataset: any) => <option key={dataset.id} value={dataset.id}>{dataset.name}</option>)}
        </select>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {[
          { label: 'Input rows', value: (report.rows_in || 0).toLocaleString(), tone: 'text-ink' },
          { label: 'Valid rows', value: (report.rows_out || 0).toLocaleString(), tone: 'text-emerald-600' },
          { label: 'Excluded rows', value: (report.excluded_records_total || 0).toLocaleString(), tone: 'text-amber-600' },
          { label: 'Duplicates detected', value: (report.duplicate_rows_found || 0).toLocaleString(), tone: 'text-slate-600' },
        ].map((item) => (
          <div key={item.label} className="card p-5"><div className="text-xs text-muted">{item.label}</div><div className={`mt-2 text-2xl font-semibold ${item.tone}`}>{item.value}</div></div>
        ))}
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="Validation findings" subtitle="Explicit, auditable cleaning actions">
          <ul className="space-y-2">
            {(report.notes || []).length === 0 && <li className="text-sm text-muted">No notes recorded.</li>}
            {(report.notes || []).map((note: string, index: number) => (
              <li key={index} className="flex gap-2 rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-ink"><AlertTriangle size={14} className="mt-0.5 shrink-0 text-amber-500" />{note}</li>
            ))}
          </ul>
          <div className="mt-4 grid grid-cols-2 gap-2 border-t border-line pt-4 text-xs">
            <div>Date parsing: <strong>{report.date_format_used || 'n/a'}</strong></div>
            <div>Revenue basis: <strong>{profile.revenue_basis || 'n/a'}</strong></div>
            <div>Invalid dates: <strong>{report.invalid_dates || 0}</strong></div>
            <div>Negative revenue lines: <strong>{report.negative_sales_rows || 0}</strong></div>
          </div>
        </Card>

        <Card title="Field coverage & analytical capabilities" subtitle="Analyses are disabled when coverage is insufficient">
          <div className="space-y-3">
            {coverage.map(([label, value]) => (
              <div key={label}>
                <div className="mb-1 flex justify-between text-xs"><span className="text-muted">{label}</span><span className="font-medium">{percent(value)}</span></div>
                <div className="h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-500" style={{ width: `${Math.min(100, value * 100)}%` }} /></div>
              </div>
            ))}
          </div>
          <div className="mt-5 flex flex-wrap gap-2">
            {Object.entries(capabilities).map(([key, enabled]) => (
              <span key={key} className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] ${enabled ? 'border-emerald-100 bg-emerald-50 text-emerald-700' : 'border-line bg-slate-50 text-slate-400'}`}>
                {enabled ? <CheckCircle2 size={12} /> : null}{key.replace(/_/g, ' ')}
              </span>
            ))}
          </div>
        </Card>
      </div>

      <Card title="Cleaned data explorer" subtitle="Search, sort and inspect validated transactions" bodyClass="p-0">
        {selectedDataset?.status !== 'ready' ? (
          <div className="p-5"><EmptyState title="Dataset not cleaned yet" message="Validate and prepare this dataset on the Datasets page to inspect cleaned rows." /></div>
        ) : preview.loading ? (
          <div className="p-5"><Loading rows={4} /></div>
        ) : preview.error ? (
          <div className="p-5"><ErrorState message={preview.error} retry={preview.reload} /></div>
        ) : preview.data ? (
          <div className="p-5">
            <DataTable
              columns={(preview.data.columns || []).map((column: string) => ({ key: column, label: column }))}
              rows={preview.data.rows} pageSize={12} searchKeys={preview.data.columns || []}
              emptyMessage="No cleaned rows to display."
            />
          </div>
        ) : null}
      </Card>
    </div>
  );
}
