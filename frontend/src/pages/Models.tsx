import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { History, RotateCw, ShieldCheck } from 'lucide-react';
import { api } from '../lib/api';
import { useFetch } from '../lib/hooks';
import { Badge, Card, ConfirmDialog, DataTable, EmptyState, ErrorState, Loading, useToast } from '../components/ui';
import { dateLabel, number, percent } from '../lib/format';

export default function Models() {
  const toast = useToast();
  const models = useFetch<any[]>('/models');
  const active = useFetch<any>('/models/active');
  const monitoring = useFetch<any>('/monitoring');
  const [recentDays, setRecentDays] = useState(90);
  const [confirm, setConfirm] = useState<number | null>(null);

  const activate = async (id: number) => {
    try {
      await api.post(`/models/${id}/activate`);
      toast.notify('Previous approved model restored and customer assignments refreshed.', 'success');
      models.reload(); active.reload(); monitoring.reload();
    } catch (error: any) { toast.notify(api.message(error), 'error'); }
    finally { setConfirm(null); }
  };

  if (models.loading || active.loading) return <Loading rows={6} />;
  if (models.error) return <ErrorState message={models.error} retry={models.reload} />;
  if (active.error) return <ErrorState message={active.error} retry={active.reload} />;
  const current = active.data;

  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">Model performance & monitoring</h2><p className="mt-1 text-sm text-muted">Registry, evaluation results, drift checks and controlled activation of model versions.</p></div>

      {!current ? <EmptyState title="No active model" message="Train and approve a model in Customer Segmentation first." /> : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {[
              ['Active version', current.version],
              ['Algorithm', current.algorithm],
              ['Segments', number(current.cluster_count)],
              ['Customers', number(current.customer_count)],
              ['Silhouette', Number(current.metrics?.silhouette_sample || 0).toFixed(3)],
              ['Davies-Bouldin', Number(current.metrics?.davies_bouldin || 0).toFixed(3)],
              ['Calinski-Harabasz', number(Math.round(current.metrics?.calinski_harabasz || 0))],
              ['Training time', `${current.training_seconds}s`],
            ].map(([label, value]) => <div key={label} className="card p-4"><div className="text-[11px] text-muted">{label}</div><div className="mt-1.5 truncate text-lg font-semibold text-ink">{value}</div></div>)}
          </div>

          <Card title="Feature contribution" subtitle="Mean absolute centroid deviation in scaled space — descriptive separation, not causal importance">
            <div className="h-[240px]"><ResponsiveContainer width="100%" height="100%">
              <BarChart data={Object.entries(current.metrics?.feature_contribution || {}).map(([name, value]) => ({ name, value: Number(value) }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} angle={-20} height={55} interval={0} />
                <YAxis tickFormatter={(value) => percent(value, 0)} tick={{ fontSize: 10, fill: '#64748B' }} />
                <Tooltip contentStyle={{ borderRadius: 10, fontSize: 12 }} formatter={(value: any) => percent(Number(value))} />
                <Bar dataKey="value" fill="#2563EB" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer></div>
          </Card>
        </>
      )}

      <Card title="Model registry" subtitle="Training creates a candidate; only you can approve activation" bodyClass="p-0">
        <div className="p-5"><DataTable columns={[
          { key: 'version', label: 'Version', render: (row) => <span className="font-semibold">{row.version}</span> },
          { key: 'algorithm', label: 'Algorithm' },
          { key: 'status', label: 'Status', render: (row) => <Badge tone={row.status === 'active' ? 'green' : row.status === 'candidate' ? 'amber' : 'slate'}>{row.status}</Badge> },
          { key: 'cluster_count', label: 'Segments' },
          { key: 'customer_count', label: 'Customers', render: (row) => number(row.customer_count) },
          { key: 'trained_at', label: 'Trained', render: (row) => dateLabel(row.trained_at) },
          { key: 'actions', label: '', sortable: false, render: (row) => row.status === 'active' ? <span className="text-xs text-muted">In production</span> : (
            <button className="btn-secondary px-2 py-1 text-[11px]" onClick={() => setConfirm(row.id)}><RotateCw size={12} /> Activate</button>
          ) },
        ]} rows={models.data || []} pageSize={10} /></div>
      </Card>

      <Card title="Distribution monitoring" subtitle={`PSI compares recent ${recentDays} days against the training feature distribution`}
        actions={<div className="flex items-center gap-2"><span className="text-xs text-muted">Window</span>
          <select className="input max-w-[100px] py-1.5" value={recentDays} onChange={(event) => setRecentDays(Number(event.target.value))}>
            {[30, 60, 90, 180].map((days) => <option key={days} value={days}>{days} days</option>)}
          </select>
          <button className="btn-secondary px-2.5 py-1.5 text-xs" onClick={() => monitoring.reload()}><History size={13} /> Recheck</button>
        </div>}>
        {monitoring.loading ? <Loading rows={4} /> : monitoring.error ? <ErrorState message={monitoring.error} retry={monitoring.reload} /> : (
          <>
            <div className="space-y-2">
              {(monitoring.data?.feature_drift || []).map((item: any) => (
                <div key={item.feature} className="flex items-center gap-3 rounded-lg border border-line px-3 py-2 text-xs">
                  <span className="w-48 truncate font-medium text-ink">{item.feature}</span>
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${item.level === 'significant' ? 'bg-red-500' : item.level === 'moderate' ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${Math.min(100, item.psi * 200)}%` }} /></div>
                  <span className="w-14 text-right font-semibold">{item.psi.toFixed(3)}</span>
                  <Badge tone={item.level === 'significant' ? 'red' : item.level === 'moderate' ? 'amber' : 'green'}>{item.level}</Badge>
                </div>
              ))}
              {!monitoring.data?.feature_drift?.length && <p className="text-sm text-muted">No comparable recent window available for drift measurement.</p>}
            </div>
            <div className="mt-5 space-y-2">
              {(monitoring.data?.warnings || []).map((warning: string, index: number) => (
                <div key={index} className="flex gap-2 rounded-lg bg-slate-50 p-3 text-xs text-ink"><ShieldCheck size={14} className="mt-0.5 shrink-0 text-brand-600" />{warning}</div>
              ))}
            </div>
            <p className="mt-4 text-[11px] text-muted">{monitoring.data?.method} {monitoring.data?.note}</p>
          </>
        )}
      </Card>

      <ConfirmDialog open={confirm !== null} title="Activate this model version?" confirmLabel="Activate"
        message="The selected version becomes production. Previous active versions are archived but remain available for restoration. Customer assignments are recomputed from the new model."
        onCancel={() => setConfirm(null)} onConfirm={() => confirm && activate(confirm)} />
    </div>
  );
}
