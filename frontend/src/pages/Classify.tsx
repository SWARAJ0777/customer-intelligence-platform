import { useEffect, useState } from 'react';
import { Info, RotateCcw, Search, ShieldAlert, Sparkles } from 'lucide-react';
import { api } from '../lib/api';
import { useFilters } from '../lib/filters';
import { useFetch } from '../lib/hooks';
import { Badge, Card, EmptyState, ErrorState, Loading, NoDatasetState, useToast } from '../components/ui';
import { money, number, percent } from '../lib/format';

export default function Classify() {
  const toast = useToast();
  const { activeDataset, datasetsLoading, datasetsError, refresh } = useFilters();
  const features = useFetch<any>(activeDataset ? '/analytics/features' : null);
  const model = useFetch<any>(activeDataset ? '/models/active' : null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const available = features.data?.available || [];
    // The saved model only consumes its own feature list. Ask for exactly
    // those values and preserve anything the user has already typed.
    const names: string[] = model.data?.features?.length
      ? model.data.features
      : available.map((feature: any) => feature.name);
    if (!names.length) return;
    setValues((current) => {
      const next: Record<string, string> = {};
      names.forEach((name) => { next[name] = current[name] ?? ''; });
      return next;
    });
  }, [features.data, model.data]);

  const analyse = async () => {
    setBusy(true); setError(''); setResult(null);
    const payload: Record<string, number> = {};
    for (const [key, value] of Object.entries(values)) {
      if (value === '') { setError(`Please enter a value for ${key}.`); setBusy(false); return; }
      const numberValue = Number(value);
      if (!Number.isFinite(numberValue) || numberValue < 0) { setError(`${key} must be a non-negative number.`); setBusy(false); return; }
      payload[key] = numberValue;
    }
    try {
      setResult(await api.post('/assignment/classify', { features: payload }));
      toast.notify('Customer assigned to an existing segment.', 'success');
    } catch (err: any) { setError(api.message(err)); }
    finally { setBusy(false); }
  };

  const clear = () => { setValues(Object.fromEntries(Object.keys(values).map((key) => [key, '']))); setResult(null); setError(''); };

  if (datasetsLoading || (activeDataset && features.loading)) return <Loading rows={5} />;
  if (datasetsError && !activeDataset) return <ErrorState message={datasetsError} retry={refresh} />;
  if (!activeDataset) return <NoDatasetState onImported={refresh} />;
  if (features.error) return <ErrorState message={features.error} retry={features.reload} />;

  const prediction = result?.prediction;
  const segment = result?.segment;
  const available = features.data?.available || [];
  const requiredFeatures = model.data?.features?.length
    ? model.data.features.map((name: string) =>
        available.find((feature: any) => feature.name === name)
        || { name, label: name, description: 'Required by the active model.' })
    : available;

  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">New customer classification</h2><p className="mt-1 text-sm text-muted">Assign a new customer to an existing segment using the saved preprocessing pipeline. No retraining occurs.</p></div>

      <div className="grid gap-5 xl:grid-cols-5">
        <Card title="Customer features" subtitle={model.data ? `Active model: ${model.data.version}` : 'No active model'} className="xl:col-span-2">
          <div className="max-h-[600px] space-y-3 overflow-y-auto pr-1">
            {requiredFeatures.map((feature: any) => (
              <label key={feature.name} className="block">
                <span className="label">{feature.label} <span className="font-mono text-[10px] text-slate-400">({feature.name})</span></span>
                <input className="input" type="number" min="0" step="any" placeholder="0" value={values[feature.name] ?? ''}
                  onChange={(event) => setValues({ ...values, [feature.name]: event.target.value })} />
                <span className="mt-1 block text-[10px] leading-snug text-muted">{feature.description}</span>
              </label>
            ))}
          </div>
          {error && <p className="mt-4 rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</p>}
          <div className="mt-5 flex gap-2 border-t border-line pt-4">
            <button className="btn-primary flex-1" disabled={busy || !model.data} onClick={analyse}><Search size={15} /> {busy ? 'Analysing…' : 'Analyse customer'}</button>
            <button className="btn-secondary" onClick={clear}><RotateCcw size={15} /> Clear form</button>
          </div>
        </Card>

        <div className="space-y-5 xl:col-span-3">
          {!result ? <Card><EmptyState title="No analysis yet" message="Enter the customer's RFM and behavioural values, then choose Analyse customer." /></Card> : (
            <>
              <Card title="Assigned segment" actions={<Badge tone={prediction.quality === 'high' ? 'green' : prediction.quality === 'medium' ? 'amber' : 'red'}>{prediction.quality} confidence band</Badge>}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div><div className="text-2xl font-semibold text-ink">{segment.label}</div><p className="mt-1 text-xs text-muted">Automated rule name: {segment.auto_label}</p></div>
                  <div className="text-right text-xs text-muted"><div>Cluster #{prediction.cluster_id}</div><div>Model {result.model_version}</div></div>
                </div>
                <p className="mt-4 rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-muted">{segment.naming_rule}</p>
                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div><div className="text-[11px] text-muted">Centroid distance</div><div className="font-semibold">{number(prediction.distance, 3)}</div></div>
                  <div><div className="text-[11px] text-muted">Assignment margin</div><div className="font-semibold">{number(prediction.assignment_margin, 3)}</div></div>
                  <div><div className="text-[11px] text-muted">Distance band</div><div className="font-semibold">{percent(prediction.distance_percentile_band, 0)}</div></div>
                  <div><div className="text-[11px] text-muted">Segment size</div><div className="font-semibold">{number(segment.size)}</div></div>
                </div>
              </Card>

              {prediction.is_ood && (
                <div className="flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"><ShieldAlert size={18} className="mt-0.5 shrink-0" />
                  <div><strong>Out-of-distribution warning.</strong><p className="mt-1 text-xs">{prediction.ood_reasons || 'Feature values differ from the training population.'} {prediction.should_abstain && 'This assignment is flagged for manual review rather than used automatically.'}</p></div>
                </div>
              )}

              <Card title="Comparison with segment median" subtitle="Relative difference (positive means above the segment median)">
                <div className="grid gap-2 sm:grid-cols-2">
                  {Object.entries(result.comparison_to_segment_median || {}).map(([key, value]: [string, any]) => (
                    <div key={key} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-xs">
                      <span className="text-muted">{key.replace(/_/g, ' ')}</span>
                      <span className={`font-semibold ${value > 0 ? 'text-emerald-600' : value < 0 ? 'text-amber-600' : 'text-muted'}`}>{value > 0 ? '+' : ''}{percent(value, 0)}</span>
                    </div>
                  ))}
                </div>
                <div className="mt-3 text-xs text-muted">Segment median revenue {money(segment.avg_monetary)}, avg orders {number(segment.avg_frequency, 1)}, avg recency {number(segment.avg_recency)} days.</div>
              </Card>

              <Card title="Business recommendations" subtitle="Generated by transparent rules from this profile">
                <ul className="space-y-2">
                  {(result.recommendations || []).map((recommendation: string, index: number) => (
                    <li key={index} className="flex gap-2 text-sm text-ink"><Sparkles size={14} className="mt-1 shrink-0 text-brand-500" />{recommendation}</li>
                  ))}
                </ul>
                <div className="mt-4 border-t border-line pt-3 text-[11px] leading-relaxed text-muted">
                  {(result.caveats || []).map((caveat: string) => <p key={caveat} className="flex gap-1.5"><Info size={12} className="mt-0.5 shrink-0" />{caveat}</p>)}
                </div>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
