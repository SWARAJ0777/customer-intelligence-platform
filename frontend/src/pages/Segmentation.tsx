import { useEffect, useState } from 'react';
import { Play, RotateCw, Save } from 'lucide-react';
import { ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts';
import { api } from '../lib/api';
import { useFilters } from '../lib/filters';
import { useFetch } from '../lib/hooks';
import { Badge, Card, ConfirmDialog, DataTable, EmptyState, ErrorState, Loading, NoDatasetState, Progress, useToast } from '../components/ui';
import { money, number, percent } from '../lib/format';

const PALETTE = ['#2563EB', '#0D9488', '#F59E0B', '#8B5CF6', '#EC4899', '#14B8A6', '#F97316', '#64748B', '#22C55E', '#0EA5E9'];

export default function Segmentation() {
  const toast = useToast();
  const { activeDataset, datasetsLoading, datasetsError, refresh } = useFilters();
  const models = useFetch<any[]>('/models');
  const active = useFetch<any>('/models/active');
  const features = useFetch<any>(activeDataset ? '/analytics/features' : null);
  const [selected, setSelected] = useState<string[]>([]);
  const [algorithms, setAlgorithms] = useState<string[]>(['kmeans', 'minibatch_kmeans', 'agglomerative']);
  const [kMin, setKMin] = useState(2);
  const [kMax, setKMax] = useState(8);
  const [maxSamples, setMaxSamples] = useState(3000);
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<any>(null);
  const [profileModelId, setProfileModelId] = useState<number | null>(null);
  const [editing, setEditing] = useState<Record<number, string>>({});
  const [confirmActivate, setConfirmActivate] = useState<number | null>(null);

  useEffect(() => {
    if (!selected.length && features.data?.available) {
      const defaults = ['recency_days', 'frequency', 'monetary', 'aov', 'total_quantity', 'lifetime_days', 'purchase_consistency'];
      setSelected(features.data.available.filter((feature: any) => defaults.includes(feature.name)).map((feature: any) => feature.name));
    }
  }, [features.data]);

  useEffect(() => {
    if (!jobId) return;
    const poll = async () => {
      try {
        const status = await api.get(`/jobs/${jobId}`);
        setJob(status);
        if (status.status === 'succeeded') {
          setJobId(null);
          models.reload(); active.reload();
          toast.notify(`Model ${status.result?.version} trained successfully.`, 'success');
          setProfileModelId(status.result?.id || null);
        } else if (status.status === 'failed' || status.status === 'cancelled') {
          setJobId(null);
          toast.notify(status.error || 'Training job stopped.', 'error');
        }
      } catch { /* transient polling error */ }
    };
    void poll();
    const timer = window.setInterval(poll, 1200);
    return () => window.clearInterval(timer);
  }, [jobId]);

  const train = async () => {
    try {
      const result = await api.post('/models/train', {
        features: selected, algorithms, k_min: kMin, k_max: kMax, max_samples: maxSamples,
      });
      setJobId(result.job_id);
      toast.notify('Training started in the background. Progress updates below.', 'info');
    } catch (error: any) { toast.notify(api.message(error), 'error'); }
  };

  const activate = async (id: number) => {
    try {
      await api.post(`/models/${id}/activate`);
      toast.notify('Model activated and customer assignments refreshed.', 'success');
      models.reload(); active.reload();
      window.dispatchEvent(new Event('aperture-refresh'));
    } catch (error: any) { toast.notify(api.message(error), 'error'); }
    finally { setConfirmActivate(null); }
  };

  const viewId = profileModelId || active.data?.id || null;
  const profiles = useFetch<any>(viewId ? `/models/${viewId}/profiles` : null);

  useEffect(() => {
    setEditing({});
  }, [viewId]);

  const rename = async (clusterId: number) => {
    if (!viewId || !editing[clusterId]?.trim()) return;
    try {
      await api.put(`/models/${viewId}/labels/${clusterId}`, { label: editing[clusterId].trim() });
      toast.notify('Business label updated. Model assignments are unchanged.', 'success');
      void profiles.reload();
    } catch (error: any) { toast.notify(api.message(error), 'error'); }
  };

  if (datasetsLoading || models.loading || (activeDataset && features.loading)) return <Loading rows={6} />;
  if (datasetsError && !activeDataset) return <ErrorState message={datasetsError} retry={refresh} />;
  if (!activeDataset) return <NoDatasetState onImported={refresh} />;
  if (models.error) return <ErrorState message={models.error} retry={models.reload} />;
  if (features.error) return <ErrorState message={features.error} retry={features.reload} />;

  const candidates = active.data?.metrics?.selection_candidates || [];
  const scatter = (profiles.data?.scatter || []).slice(0, 1200);

  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">Customer segmentation</h2><p className="mt-1 text-sm text-muted">Train, compare and activate unsupervised clustering models on customer-level features.</p></div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card title="Training configuration" subtitle="All candidates use the same preprocessing pipeline" className="xl:col-span-2">
          {features.loading ? <Loading rows={4} /> : (
            <>
              <p className="label">Analytical features</p>
              <div className="mb-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {(features.data?.available || []).map((feature: any) => (
                  <label key={feature.name} className="flex items-start gap-2 rounded-lg border border-line p-2.5 text-xs" title={feature.description}>
                    <input type="checkbox" className="mt-0.5 accent-blue-600" checked={selected.includes(feature.name)}
                      onChange={(event) => setSelected(event.target.checked ? [...selected, feature.name] : selected.filter((name) => name !== feature.name))} />
                    <span><span className="font-medium text-ink">{feature.label}</span><span className="mt-0.5 block text-[10px] leading-snug text-muted">{feature.name}</span></span>
                  </label>
                ))}
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                <label><span className="label">Minimum k</span><input type="number" min="2" className="input" value={kMin} onChange={(e) => setKMin(Number(e.target.value))} /></label>
                <label><span className="label">Maximum k</span><input type="number" min="3" className="input" value={kMax} onChange={(e) => setKMax(Number(e.target.value))} /></label>
                <label><span className="label">Evaluation sample</span><input type="number" min="500" className="input" value={maxSamples} onChange={(e) => setMaxSamples(Number(e.target.value))} /></label>
              </div>
              <p className="label mt-4">Algorithms to compare</p>
              <div className="flex flex-wrap gap-2">
                {['kmeans', 'minibatch_kmeans', 'gmm', 'agglomerative', 'dbscan'].map((algorithm) => (
                  <button key={algorithm} onClick={() => setAlgorithms(algorithms.includes(algorithm) ? algorithms.filter((item) => item !== algorithm) : [...algorithms, algorithm])}
                    className={`chip ${algorithms.includes(algorithm) ? 'border-brand-200 bg-brand-50 text-brand-700' : ''}`}>{algorithm}</button>
                ))}
              </div>
              <button className="btn-primary mt-5 w-full" disabled={Boolean(jobId) || selected.length < 2} onClick={train}><Play size={15} /> {jobId ? 'Training…' : 'Train & compare models'}</button>
            </>
          )}
        </Card>

        <Card title="Model lifecycle" subtitle="A trained model is a candidate until you approve activation">
          {job && <div className="mb-4 rounded-lg border border-line bg-slate-50 p-3"><Progress value={job.progress} label={job.message} /></div>}
          {(models.data || []).length === 0 ? <EmptyState title="No models yet" message="Configure features and train a model to discover segments." /> : (
            <div className="space-y-2">
              {models.data!.map((model: any) => (
                <div key={model.id} className={`rounded-lg border p-3 ${model.id === viewId ? 'border-brand-200 bg-brand-50/60' : 'border-line'}`}>
                  <div className="flex items-center justify-between gap-2">
                    <button className="text-left text-[13px] font-semibold text-ink hover:text-brand-600" onClick={() => setProfileModelId(model.id)}>{model.version}</button>
                    <div className="flex gap-1"><Badge tone={model.status === 'active' ? 'green' : model.status === 'candidate' ? 'amber' : 'slate'}>{model.status}</Badge></div>
                  </div>
                  <p className="mt-1 text-[11px] text-muted">{model.algorithm} · {model.cluster_count} segments · {number(model.customer_count)} customers</p>
                  <div className="mt-2 flex gap-3 text-[11px] text-muted">
                    <span>silhouette {model.metrics?.silhouette_sample !== undefined ? Number(model.metrics.silhouette_sample).toFixed(3) : '—'}</span>
                    <span>{model.training_seconds}s</span>
                  </div>
                  {model.status !== 'active' && <button className="btn-secondary mt-2.5 px-2.5 py-1 text-[11px]" onClick={() => setConfirmActivate(model.id)}><RotateCw size={12} /> Approve & activate</button>}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {candidates.length > 0 && (
        <Card title="Candidate model comparison" subtitle="Selection score combines silhouette, Davies-Bouldin, Calinski-Harabasz and stability">
          <DataTable
            columns={[
              { key: 'algorithm', label: 'Algorithm' },
              { key: 'k', label: 'Clusters' },
              { key: 'score', label: 'Selection score', render: (row) => <strong>{Number(row.score).toFixed(3)}</strong> },
              { key: 'sil', label: 'Silhouette', render: (row) => Number(row.metrics?.silhouette).toFixed(3) },
              { key: 'db', label: 'Davies-Bouldin', render: (row) => Number(row.metrics?.davies_bouldin).toFixed(3) },
              { key: 'ch', label: 'Calinski-Harabasz', render: (row) => Number(row.metrics?.calinski_harabasz).toFixed(0) },
              { key: 'stab', label: 'Stability', render: (row) => percent(row.metrics?.stability, 0) },
              { key: 'min', label: 'Min cluster share', render: (row) => percent(row.metrics?.min_cluster_share, 1) },
            ]}
            rows={candidates} pageSize={10}
          />
        </Card>
      )}

      {viewId && profiles.loading && <Card><Loading rows={4} /></Card>}
      {viewId && profiles.error && <ErrorState message={profiles.error} retry={profiles.reload} />}
      {viewId && profiles.data && (
        <>
          <div className="grid gap-5 xl:grid-cols-3">
            <Card title="Segment profiles" subtitle={`${profiles.data.profiles?.length || 0} discovered segments with transparent naming`} className="xl:col-span-2" bodyClass="p-0">
              <div className="space-y-3 p-5">
                {(profiles.data.profiles || []).map((profile: any) => (
                  <div key={profile.cluster_id} className="rounded-lg border border-line p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2"><span className="h-3 w-3 rounded-full" style={{ background: PALETTE[profile.cluster_id % PALETTE.length] }} /><h4 className="text-sm font-semibold text-ink">{profile.label}</h4>{profile.customised && <Badge tone="brand">custom label</Badge>}</div>
                      <div className="flex items-center gap-2"><span className="chip">{number(profile.size)} customers · {percent(profile.share)}</span><span className="chip">{money(profile.revenue)} revenue · {percent(profile.revenue_share)}</span></div>
                    </div>
                    <p className="mt-2 text-[11px] leading-relaxed text-muted">{profile.naming_rule}</p>
                    <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                      <div><span className="text-muted">Avg recency</span><div className="font-semibold text-ink">{number(profile.avg_recency)} d</div></div>
                      <div><span className="text-muted">Avg frequency</span><div className="font-semibold text-ink">{number(profile.avg_frequency, 1)}</div></div>
                      <div><span className="text-muted">Avg order value</span><div className="font-semibold text-ink">{money(profile.avg_aov)}</div></div>
                      <div><span className="text-muted">Avg spend</span><div className="font-semibold text-ink">{money(profile.avg_monetary)}</div></div>
                    </div>
                    <div className="mt-3 flex items-center gap-2 border-t border-line pt-3">
                      <input className="input max-w-xs py-1.5 text-xs" placeholder="Custom business label" value={editing[profile.cluster_id] ?? profile.label}
                        onChange={(event) => setEditing({ ...editing, [profile.cluster_id]: event.target.value })} />
                      <button className="btn-secondary px-2.5 py-1.5 text-xs" onClick={() => rename(profile.cluster_id)}><Save size={13} /> Rename</button>
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <Card title="Customer space (PCA)" subtitle={`2-component projection · ${percent(profiles.data.pca_variance_explained?.[0] || 0, 0)} + ${percent(profiles.data.pca_variance_explained?.[1] || 0, 0)} variance explained`}>
              <div className="h-[380px]">
                {scatter.length ? <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 10, right: 10, bottom: 10, left: 0 }}>
                    <XAxis type="number" dataKey="x" name="PC1" tick={{ fontSize: 10, fill: '#64748B' }} />
                    <YAxis type="number" dataKey="y" name="PC2" tick={{ fontSize: 10, fill: '#64748B' }} />
                    <ZAxis range={[20, 20]} />
                    <Tooltip cursor={{ strokeDasharray: '3 3' }} contentStyle={{ borderRadius: 10, fontSize: 11 }} />
                    {Array.from(new Set(scatter.map((point: any) => point.cluster))).map((cluster: any) => (
                      <Scatter key={cluster} name={`Segment ${cluster}`} data={scatter.filter((point: any) => point.cluster === cluster)} fill={PALETTE[cluster % PALETTE.length]} />
                    ))}
                  </ScatterChart>
                </ResponsiveContainer> : <EmptyState title="No projection available" />}
              </div>
            </Card>
          </div>
        </>
      )}

      <ConfirmDialog open={confirmActivate !== null} title="Activate this model?" danger={false} confirmLabel="Activate model"
        message="Activation replaces the current production model, recomputes every customer's segment assignment, and makes the new version the default for dashboards and classification."
        onCancel={() => setConfirmActivate(null)} onConfirm={() => confirmActivate && activate(confirmActivate)} />
    </div>
  );
}
