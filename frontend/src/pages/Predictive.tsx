import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { BrainCircuit, CheckCircle2, Info, Play, ShieldAlert, XCircle } from 'lucide-react';
import { api } from '../lib/api';
import { useFilters } from '../lib/filters';
import { useFetch } from '../lib/hooks';
import { Badge, Card, DataTable, ErrorState, Loading, NoDatasetState, useToast } from '../components/ui';
import { money, number, percent, shortDate } from '../lib/format';

export default function Predictive() {
  const toast = useToast();
  const { activeDataset, datasetsLoading, datasetsError, refresh } = useFilters();
  const profile = useFetch<any>(activeDataset ? '/intelligence/profile' : null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [supervisedResult, setSupervisedResult] = useState<any>(null);
  const [targetCol, setTargetCol] = useState('');

  if (datasetsLoading || (activeDataset && profile.loading)) return <Loading rows={6} />;
  if (datasetsError && !activeDataset) return <ErrorState message={datasetsError} retry={refresh} />;
  if (!activeDataset) return <NoDatasetState onImported={refresh} />;
  if (profile.error) return <ErrorState message={profile.error} retry={profile.reload} />;

  const tasks = profile.data?.tasks || [];
  const targetCandidates = profile.data?.target_candidates || [];
  const limitations = profile.data?.limitations || [];
  const temporalSupported = tasks.some((t: any) => t.key === 'temporal_churn' && t.supported);

  const runTemporal = async () => {
    setBusy(true);
    try {
      const data = await api.post('/predictive/run');
      setResult(data);
      toast.notify(`Predictive evaluation completed in ${data.runtime_seconds}s.`, 'success');
    } catch (err: any) {
      toast.notify(api.message(err), 'error');
    } finally {
      setBusy(false);
    }
  };

  const runTarget = async () => {
    const chosen = targetCol || targetCandidates[0]?.column;
    if (!chosen) return;
    setBusy(true);
    try {
      const data = await api.post(`/predictive/run?target_column=${encodeURIComponent(chosen)}`);
      setSupervisedResult(data);
      toast.notify(`Target classification for "${chosen}" completed in ${data.runtime_seconds}s.`, 'success');
    } catch (err: any) {
      toast.notify(api.message(err), 'error');
    } finally {
      setBusy(false);
    }
  };

  const prop = result?.propensity_churn;
  const clv = result?.clv_regression;
  const cm = prop?.test_metrics?.confusion_matrix;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink">Predictive analytics &amp; AI</h2>
          <p className="mt-1 text-sm text-muted">
            Automatic task suitability detection, leak-free temporal churn/CLV modeling, and baseline-compared evaluation.
          </p>
        </div>
        {temporalSupported && (
          <button className="btn-primary" disabled={busy} onClick={runTemporal}>
            <Play size={15} /> {busy ? 'Training & evaluating…' : 'Run temporal churn & CLV models'}
          </button>
        )}
      </div>

      <Card
        title={<span className="flex items-center gap-2"><BrainCircuit size={16} className="text-brand-600" /> Supported analytical capabilities</span>}
        subtitle={`${profile.data?.dataset?.name} · ${number(profile.data?.dataset?.rows)} rows · ${number(profile.data?.dataset?.customers)} customers`}
      >
        <div className="grid gap-3 md:grid-cols-2">
          {tasks.map((task: any) => (
            <div key={task.key} className="rounded-lg border border-line bg-slate-50/60 p-3.5">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-sm font-semibold text-ink">
                  {task.supported ? <CheckCircle2 size={15} className="text-emerald-600" /> : <XCircle size={15} className="text-slate-400" />}
                  {task.title}
                </span>
                <Badge tone={task.supported ? 'green' : 'slate'}>{task.supported ? 'supported' : 'unavailable'}</Badge>
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{task.reason}</p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {(task.models || []).map((m: string) => <span key={m} className="chip text-[11px]">{m}</span>)}
              </div>
            </div>
          ))}
        </div>

        {limitations.length > 0 && (
          <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <strong className="flex items-center gap-1.5"><ShieldAlert size={14} /> Dataset limitations</strong>
            <ul className="mt-1.5 space-y-1">
              {limitations.map((lim: string, idx: number) => <li key={idx}>• {lim}</li>)}
            </ul>
          </div>
        )}
      </Card>

      {targetCandidates.length > 0 && (
        <Card title="Labeled target classification" subtitle="Train Logistic Regression, Random Forest, and HistGradientBoosting on an explicit target column">
          <div className="flex flex-wrap items-end gap-3">
            <label className="block min-w-[220px]">
              <span className="label">Detected target column</span>
              <select className="input" value={targetCol || targetCandidates[0]?.column} onChange={(e) => setTargetCol(e.target.value)}>
                {targetCandidates.map((cand: any) => (
                  <option key={cand.column} value={cand.column}>{cand.column} ({cand.unique_values} classes)</option>
                ))}
              </select>
            </label>
            <button className="btn-primary" disabled={busy} onClick={runTarget}>
              <Play size={15} /> {busy ? 'Evaluating…' : 'Train & evaluate target classifier'}
            </button>
          </div>
          {supervisedResult && (
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
              {[
                ['Selected model', supervisedResult.evaluation.selected_model],
                ['Test ROC-AUC', supervisedResult.evaluation.test_metrics.roc_auc ?? '—'],
                ['Test PR-AUC', supervisedResult.evaluation.test_metrics.pr_auc ?? '—'],
                ['Test F1', supervisedResult.evaluation.test_metrics.f1],
                ['Baseline ROC-AUC', supervisedResult.evaluation.baseline_test_metrics.roc_auc ?? '—'],
              ].map(([label, val]) => (
                <div key={String(label)} className="rounded-lg bg-slate-50 p-3">
                  <div className="text-[11px] text-muted">{label}</div>
                  <div className="mt-1 truncate text-sm font-semibold text-ink">{String(val)}</div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {result && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <div className="card p-4">
              <div className="text-xs text-muted">Customers scored</div>
              <div className="mt-1.5 text-2xl font-semibold text-ink tabular-nums">{number(result.summary.customers_scored)}</div>
              <div className="mt-1 text-[11px] text-muted">Window: {shortDate(result.temporal_window.observation_start)} → {shortDate(result.temporal_window.cutoff_date)}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-muted">High churn-risk share</div>
              <div className="mt-1.5 text-2xl font-semibold text-amber-600 tabular-nums">{percent(result.summary.high_churn_risk_share)}</div>
              <div className="mt-1 text-[11px] text-muted">{number(result.summary.high_churn_risk_customers)} customers ≥ 70% risk</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-muted">Mean purchase propensity</div>
              <div className="mt-1.5 text-2xl font-semibold text-brand-600 tabular-nums">{percent(result.summary.mean_purchase_probability)}</div>
              <div className="mt-1 text-[11px] text-muted">Test ROC-AUC {prop.test_metrics.roc_auc} vs baseline {prop.baseline_test_metrics.roc_auc}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-muted">Predicted future spend</div>
              <div className="mt-1.5 text-2xl font-semibold text-emerald-600 tabular-nums">{money(result.summary.total_predicted_future_spend)}</div>
              <div className="mt-1 text-[11px] text-muted">CLV Test MAE {money(clv.test_metrics.mae)} (R² {clv.test_metrics.r2})</div>
            </div>
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card title="Churn / purchase propensity evaluation" subtitle={`Selected: ${prop.selected_model} · Split ${prop.split.train}/${prop.split.validation}/${prop.split.test} (Train/Val/Test)`}>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {[
                  ['Test ROC-AUC', prop.test_metrics.roc_auc],
                  ['Baseline ROC-AUC', prop.baseline_test_metrics.roc_auc],
                  ['Test PR-AUC', prop.test_metrics.pr_auc],
                  ['Test F1', prop.test_metrics.f1],
                  ['Brier score', prop.test_metrics.brier_score],
                  ['Train ROC-AUC', prop.train_metrics.roc_auc],
                ].map(([label, val]) => (
                  <div key={String(label)} className="rounded-lg bg-slate-50 p-3">
                    <div className="text-[11px] text-muted">{label}</div>
                    <div className="mt-1 text-base font-semibold text-ink tabular-nums">{val ?? '—'}</div>
                  </div>
                ))}
              </div>
              {cm && (
                <div className="mt-4 rounded-lg border border-line p-3 text-xs">
                  <div className="mb-2 font-medium text-ink">Held-out Test Confusion Matrix</div>
                  <div className="grid grid-cols-2 gap-2 text-center">
                    <div className="rounded bg-emerald-50 p-2 text-emerald-800">TN: <strong>{cm[0][0]}</strong></div>
                    <div className="rounded bg-amber-50 p-2 text-amber-800">FP: <strong>{cm[0][1]}</strong></div>
                    <div className="rounded bg-amber-50 p-2 text-amber-800">FN: <strong>{cm[1][0]}</strong></div>
                    <div className="rounded bg-emerald-50 p-2 text-emerald-800">TP: <strong>{cm[1][1]}</strong></div>
                  </div>
                </div>
              )}
            </Card>

            <Card title="Permutation feature importance" subtitle="Drop in held-out test ROC-AUC when each feature is permuted">
              <div className="h-[260px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={prop.feature_importance || []} layout="vertical" margin={{ left: 20, right: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" horizontal={false} />
                    <XAxis type="number" tick={{ fontSize: 11, fill: '#64748B' }} />
                    <YAxis type="category" dataKey="feature" width={140} tick={{ fontSize: 11, fill: '#64748B' }} />
                    <Tooltip contentStyle={{ borderRadius: 10, fontSize: 12 }} />
                    <Bar dataKey="importance" fill="#2563EB" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <Card title="CLV future-spend regression" subtitle={`Selected: ${clv.selected_model} vs Ridge baseline`}>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ['Test MAE', money(clv.test_metrics.mae)],
                ['Baseline MAE', money(clv.baseline_test_metrics.mae)],
                ['Test RMSE', money(clv.test_metrics.rmse)],
                ['Test R²', clv.test_metrics.r2],
              ].map(([label, val]) => (
                <div key={String(label)} className="rounded-lg bg-slate-50 p-3">
                  <div className="text-[11px] text-muted">{label}</div>
                  <div className="mt-1 text-base font-semibold text-ink tabular-nums">{val}</div>
                </div>
              ))}
            </div>
          </Card>

          <Card title="Customer propensity &amp; CLV predictions" subtitle="Top 250 customers sorted by predicted future-window spend" bodyClass="p-0">
            <div className="p-5">
              <DataTable
                columns={[
                  { key: 'customer', label: 'Customer' },
                  { key: 'historical_monetary', label: 'Historical spend', render: (r) => money(r.historical_monetary) },
                  { key: 'historical_frequency', label: 'Orders', render: (r) => number(r.historical_frequency) },
                  { key: 'purchase_probability', label: 'Purchase prob.', render: (r) => percent(r.purchase_probability) },
                  { key: 'churn_risk', label: 'Churn risk', render: (r) => percent(r.churn_risk) },
                  {
                    key: 'risk_band',
                    label: 'Risk band',
                    render: (r) => <Badge tone={r.risk_band === 'high' ? 'red' : r.risk_band === 'medium' ? 'amber' : 'green'}>{r.risk_band}</Badge>,
                  },
                  { key: 'predicted_future_spend', label: 'Predicted CLV spend', render: (r) => money(r.predicted_future_spend) },
                ]}
                rows={result.predictions || []}
                pageSize={12}
                searchKeys={['customer', 'risk_band']}
              />
            </div>
          </Card>

          <div className="rounded-xl border border-line bg-white p-4 text-xs text-muted">
            {(result.caveats || []).map((c: string, i: number) => (
              <p key={i} className="flex gap-2"><Info size={13} className="mt-0.5 shrink-0 text-brand-500" />{c}</p>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
