import { useState } from 'react';
import { Download, FileBarChart, Loader2 } from 'lucide-react';
import { api, downloadFile } from '../lib/api';
import { useFetch } from '../lib/hooks';
import { useFilters } from '../lib/filters';
import { Card, EmptyState, ErrorState, Loading, useToast } from '../components/ui';
import { humanBytes } from '../lib/format';

const REPORTS = [
  { kind: 'segmentation', title: 'Customer Segmentation Report', description: 'KPIs, segments, profiles, evidence-backed recommendations and limitations.' },
  { kind: 'segment_profile', title: 'Individual Segment Profile', description: 'Deep dive into one cluster with medians and the naming rule.' },
  { kind: 'customers', title: 'Customer-Level Classification Results', description: 'Every customer with RFM features and assigned segment.' },
  { kind: 'rfm', title: 'RFM Analysis Report', description: 'Recency, frequency, monetary and behavioural features by customer.' },
  { kind: 'insights', title: 'Business Insights Report', description: 'Recommendations with the evidence behind each finding.' },
  { kind: 'model_evaluation', title: 'Model Evaluation Report', description: 'Selected model, all candidates, metrics and selection method.' },
  { kind: 'data_quality', title: 'Data Quality Report', description: 'Validation findings, exclusions and cleaning actions.' },
];

export default function Reports() {
  const toast = useToast();
  const { query } = useFilters();
  const models = useFetch<any[]>('/models');
  const [busy, setBusy] = useState<string | null>(null);
  const [cluster, setCluster] = useState('0');

  const generate = async (kind: string, format: string) => {
    setBusy(`${kind}-${format}`);
    try {
      const result = await api.post('/reports/generate', {
        kind, format, filters: query, options: { cluster_id: Number(cluster) },
      });
      await downloadFile(`/reports/download/${result.filename}`, result.filename);
      toast.notify(`${result.filename} generated (${humanBytes(result.bytes)}).`, 'success');
    } catch (error: any) { toast.notify(api.message(error), 'error'); }
    finally { setBusy(null); }
  };

  if (models.loading) return <Loading rows={5} />;
  if (models.error) return <ErrorState message={models.error} retry={models.reload} />;
  if (!models.data?.length) return <EmptyState title="No model available" message="Model evaluation and segmentation reports require a trained model." />;

  const activeModel = models.data.find((model: any) => model.status === 'active') || models.data[0];

  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">Reports & export</h2><p className="mt-1 text-sm text-muted">Generated from the active dataset, active filters and current model — never from hardcoded values.</p></div>

      <Card title="Report options" subtitle="Applies to segment profile reports">
        <label className="block max-w-xs"><span className="label">Segment (cluster ID)</span>
          <select className="input" value={cluster} onChange={(event) => setCluster(event.target.value)}>
            {Array.from({ length: activeModel?.cluster_count || 2 }).map((_, index) => <option key={index} value={index}>Cluster {index}</option>)}
          </select>
        </label>
      </Card>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {REPORTS.map((report) => (
          <Card key={report.kind} title={<span className="flex items-center gap-2"><FileBarChart size={16} className="text-brand-600" />{report.title}</span>}>
            <p className="min-h-[42px] text-xs leading-relaxed text-muted">{report.description}</p>
            <div className="mt-4 flex gap-2">
              {['pdf', 'xlsx', 'csv'].map((format) => (
                <button key={format} className="btn-secondary flex-1 px-2 py-1.5 text-xs" disabled={Boolean(busy)}
                  onClick={() => generate(report.kind, format)}>
                  {busy === `${report.kind}-${format}` ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />}
                  {format.toUpperCase()}
                </button>
              ))}
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
