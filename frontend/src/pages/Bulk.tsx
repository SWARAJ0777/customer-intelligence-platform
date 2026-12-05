import { useState } from 'react';
import { Download, FileSpreadsheet, UploadCloud } from 'lucide-react';
import { api, downloadFile } from '../lib/api';
import { useFetch } from '../lib/hooks';
import { Badge, Card, DataTable, EmptyState, ErrorState, Loading, useToast } from '../components/ui';
import { number } from '../lib/format';

export default function Bulk() {
  const toast = useToast();
  const model = useFetch<any>('/models/active');
  const features = useFetch<any>('/analytics/features');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState('');

  const run = async () => {
    if (!file) return;
    setBusy(true); setError(''); setResult(null);
    try {
      const output = await api.upload('/assignment/bulk', file);
      setResult(output);
      if (output.status === 'invalid') toast.notify(output.message, 'error');
      else toast.notify(`Assigned ${output.valid_rows.toLocaleString()} customers in ${number(output.ood_rows)} flagged as unusual.`, 'success');
    } catch (err: any) { setError(api.message(err)); }
    finally { setBusy(false); }
  };

  if (features.loading || model.loading) return <Loading rows={5} />;

  const required = (features.data?.available || []).map((item: any) => item.name);
  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">Bulk customer assignment</h2><p className="mt-1 text-sm text-muted">Upload a table of new customers; the saved pipeline assigns segments and flags unusual records.</p></div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card title="Batch file" subtitle={model.data ? `Using ${model.data.version}` : 'No active model'}>
          <div className="rounded-lg border-2 border-dashed border-line bg-slate-50/70 p-6 text-center">
            <UploadCloud size={24} className="mx-auto text-brand-500" />
            <p className="mt-2 text-sm font-medium">CSV or Excel feature table</p>
            <p className="mt-1 text-xs text-muted">One row per customer, with the feature columns below. Max 50 MB.</p>
            <input type="file" accept=".csv,.xlsx,.xls" className="mt-4 block w-full text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-brand-600 file:px-3 file:py-2 file:text-white"
              onChange={(event) => setFile(event.target.files?.[0] || null)} />
            {file && <p className="mt-2 text-xs text-muted">{file.name}</p>}
            <button className="btn-primary mt-4 w-full" disabled={!file || busy || !model.data} onClick={run}>{busy ? 'Assigning…' : 'Assign all customers'}</button>
          </div>
          {error && <p className="mt-3 rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</p>}
        </Card>

        <Card title="Required columns" subtitle="Derived from the active model's feature schema" className="xl:col-span-2">
          <div className="flex flex-wrap gap-2">
            {required.map((name: string) => <span key={name} className="chip font-mono">{name}</span>)}
          </div>
          <p className="mt-4 text-xs leading-relaxed text-muted">
            Missing, negative or non-numeric values are reported as invalid rows and excluded, not silently replaced. Customers outside the training distribution are flagged, and severe cases are marked for abstention instead of a forced assignment. The model is never retrained during bulk assignment.
          </p>
        </Card>
      </div>

      {result && (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            {[
              ['Rows received', result.total_rows], ['Valid', result.valid_rows], ['Invalid', result.invalid_rows],
              ['OOD flagged', result.ood_rows], ['Abstentions', result.abstentions],
            ].map(([label, value]) => <div key={String(label)} className="card p-4"><div className="text-[11px] text-muted">{label}</div><div className="mt-1 text-xl font-semibold text-ink">{number(Number(value))}</div></div>)}
          </div>

          {result.status === 'ok' && (
            <Card title="Assignment results" subtitle={`${result.assigned?.length || 0} rows shown`} actions={
              <button className="btn-primary px-3 py-1.5 text-xs" onClick={() => downloadFile(`/assignment/bulk/${result.download_token}/download`, `customer_assignments_${result.download_token}.csv`)}><Download size={14} /> Export CSV</button>
            } bodyClass="p-0">
              <div className="p-5"><DataTable
                columns={[
                  ...required.slice(0, 6).map((name: string) => ({ key: name, label: name.replace(/_/g, ' '), render: (row: any) => number(Number(row[name]), 2) })),
                  { key: 'segment', label: 'Segment', render: (row: any) => <Badge tone="brand">{row.segment}</Badge> },
                  { key: 'quality', label: 'Quality', render: (row: any) => <Badge tone={row.quality === 'high' ? 'green' : row.quality === 'medium' ? 'amber' : 'red'}>{row.quality}</Badge> },
                  { key: 'ood_flag', label: 'OOD', render: (row: any) => row.ood_flag ? <Badge tone="red">flagged</Badge> : <span className="text-xs text-muted">—</span> },
                ]}
                rows={result.assigned || []} pageSize={12} searchKeys={['segment']}
              /></div>
            </Card>
          )}

          {result.invalid?.length > 0 && (
            <Card title="Invalid records" subtitle="These rows were excluded from assignment" bodyClass="p-0">
              <div className="p-5"><DataTable columns={[
                { key: 'row', label: 'CSV row' }, { key: 'reason', label: 'Reason' },
              ]} rows={result.invalid} pageSize={10} /></div>
            </Card>
          )}
        </>
      )}

      {!result && <Card><EmptyState title="No batch processed yet" message="Upload a feature table to generate classifications." /></Card>}
    </div>
  );
}
