import { useState } from 'react';
import { AlertTriangle, Play } from 'lucide-react';
import { api } from '../lib/api';
import { useFilters } from '../lib/filters';
import { useFetch } from '../lib/hooks';
import { Card, DataTable, ErrorState, Loading, NoDatasetState, useToast } from '../components/ui';
import { money, number, percent } from '../lib/format';

export default function Simulation() {
  const toast = useToast();
  const { activeDataset, datasetsLoading, datasetsError, refresh } = useFilters();
  const dashboard = useFetch<any>(activeDataset ? '/analytics/dashboard' : null);
  const [frequency, setFrequency] = useState(0.1);
  const [aov, setAov] = useState(0.05);
  const [retention, setRetention] = useState(0.1);
  const [budget, setBudget] = useState(100000);
  const [allocation, setAllocation] = useState<Record<string, string>>({});
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const segments = dashboard.data?.charts?.segment_distribution || [];
  const run = async () => {
    setBusy(true);
    try {
      const output = await api.post('/simulation', {
        frequency_uplift: frequency, aov_uplift: aov, retention_uplift: retention, budget,
        allocation: Object.fromEntries(Object.entries(allocation).map(([key, value]) => [key, Number(value) || 0])),
      });
      setResult(output);
    } catch (error: any) { toast.notify(api.message(error), 'error'); }
    finally { setBusy(false); }
  };

  if (datasetsLoading || (activeDataset && dashboard.loading)) return <Loading rows={5} />;
  if (datasetsError && !activeDataset) return <ErrorState message={datasetsError} retry={refresh} />;
  if (!activeDataset) return <NoDatasetState onImported={refresh} />;
  const currency = dashboard.data?.kpis?.currency || '$';

  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">What-if scenario simulation</h2><p className="mt-1 text-sm text-muted">Explore arithmetic impacts under assumptions you control. These are not forecasts.</p></div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card title="Scenario inputs" subtitle="Adjust assumptions and recalculate">
          {[
            ['Repeat purchase uplift', frequency, setFrequency, 'Increase in orders per customer'],
            ['Average order value uplift', aov, setAov, 'Increase in average basket value'],
            ['Retention uplift', retention, setRetention, 'Applied at half strength to at-risk groups'],
          ].map(([label, value, setter, hint]: any) => (
            <div key={label} className="mb-5">
              <div className="mb-1.5 flex justify-between text-xs"><span className="font-medium text-ink">{label}</span><span className="font-semibold text-brand-600">{percent(value, 0)}</span></div>
              <input type="range" min="-0.5" max="1" step="0.01" className="w-full accent-blue-600" value={value} onChange={(event) => setter(Number(event.target.value))} />
              <p className="mt-1 text-[11px] text-muted">{hint}</p>
            </div>
          ))}
          <label className="block"><span className="label">Marketing budget ({currency})</span><input type="number" min="0" className="input" value={budget} onChange={(event) => setBudget(Number(event.target.value))} /></label>
          <button className="btn-primary mt-5 w-full" disabled={busy} onClick={run}><Play size={15} /> {busy ? 'Calculating…' : 'Run scenario'}</button>
        </Card>

        <Card title="Budget allocation by segment" subtitle="Enter relative weights; they are normalised automatically" className="xl:col-span-2">
          {segments.length ? <div className="space-y-3">
            {segments.map((segment: any) => (
              <div key={segment.segment} className="flex items-center gap-3">
                <span className="w-52 truncate text-xs text-ink">{segment.segment}</span>
                <input type="number" min="0" className="input max-w-[120px]" placeholder="0" value={allocation[segment.segment] ?? ''}
                  onChange={(event) => setAllocation({ ...allocation, [segment.segment]: event.target.value })} />
                <span className="text-[11px] text-muted">relative weight</span>
              </div>
            ))}
          </div> : <p className="text-sm text-muted">No active segmentation available. Train a model first.</p>}
        </Card>
      </div>

      {result && !result.empty && (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            {[
              ['Baseline revenue', money(result.baseline_revenue, currency)],
              ['Scenario revenue', money(result.scenario_revenue, currency)],
              ['Incremental revenue', money(result.incremental_revenue, currency)],
              ['Relative change', percent(result.incremental_percentage)],
            ].map(([label, value]) => <div key={label} className="card p-5"><div className="text-xs text-muted">{label}</div><div className="mt-2 text-2xl font-semibold text-ink">{value}</div></div>)}
          </div>
          <Card title="Segment-level scenario" subtitle="Arithmetic projection using the stated assumptions" bodyClass="p-0">
            <div className="p-5"><DataTable columns={[
              { key: 'segment', label: 'Segment' },
              { key: 'customers', label: 'Customers', render: (row) => number(row.customers) },
              { key: 'baseline_revenue', label: 'Baseline', render: (row) => money(row.baseline_revenue, currency) },
              { key: 'scenario_revenue', label: 'Scenario', render: (row) => money(row.scenario_revenue, currency) },
              { key: 'incremental_revenue', label: 'Incremental', render: (row) => money(row.incremental_revenue, currency) },
              { key: 'budget_allocation', label: 'Budget', render: (row) => money(row.budget_allocation, currency) },
              { key: 'assumed_budget_share', label: 'Share', render: (row) => percent(row.assumed_budget_share) },
            ]} rows={result.segments || []} pageSize={10} /></div>
          </Card>
        </>
      )}

      <div className="flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><AlertTriangle size={18} className="mt-0.5 shrink-0" />
        <div><strong>Hypothetical scenario.</strong><p className="mt-1 text-xs leading-relaxed">{result?.disclaimer || 'Results are arithmetic projections under your assumptions, not guaranteed outcomes. Clustering alone does not establish causal relationships or campaign effectiveness.'}</p>
          {(result?.assumptions || []).map((assumption: string, index: number) => <p key={index} className="mt-1 text-[11px]">• {assumption}</p>)}
        </div>
      </div>
    </div>
  );
}
