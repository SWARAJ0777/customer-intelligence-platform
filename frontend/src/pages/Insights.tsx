import { AlertTriangle, ArrowUpRight, CheckCircle2, Info, Lightbulb } from 'lucide-react';
import FilterBar from '../components/FilterBar';
import { Card, EmptyState, ErrorState, Loading, Badge, NoDatasetState } from '../components/ui';
import { useFetch } from '../lib/hooks';
import { useFilters } from '../lib/filters';

const tones: Record<string, 'green' | 'amber' | 'brand' | 'slate'> = { positive: 'green', warning: 'amber', info: 'brand', neutral: 'slate' };

export default function Insights() {
  const { query, activeDataset, datasetsLoading, datasetsError, refresh } = useFilters();
  const { data, loading, error, reload } = useFetch<any>(activeDataset ? '/insights' : null, query);
  if (datasetsLoading || (activeDataset && loading)) return <Loading rows={6} />;
  if (datasetsError && !activeDataset) return <ErrorState message={datasetsError} retry={refresh} />;
  if (!activeDataset) return <NoDatasetState onImported={refresh} />;
  if (error) return <ErrorState message={error} retry={reload} />;
  if (!data || data.empty) return <><FilterBar /><EmptyState title="No insights available" message={data?.message} /></>;

  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">Business insights</h2><p className="mt-1 text-sm text-muted">Rule-based recommendations, each backed by measured evidence from the current selection.</p></div>
      <FilterBar />
      <div className="rounded-lg border border-brand-100 bg-brand-50 p-3 text-xs text-brand-700">{data.basis} Findings are descriptive and do not establish causal effects.</div>

      <div className="grid gap-4 lg:grid-cols-2">
        {(data.insights || []).map((insight: any, index: number) => {
          const Icon = insight.severity === 'warning' ? AlertTriangle : insight.severity === 'positive' ? CheckCircle2 : insight.severity === 'info' ? Info : Lightbulb;
          return (
            <Card key={`${insight.key}-${index}`} title={<span className="flex items-center gap-2"><Icon size={16} className="text-brand-600" />{insight.title}</span>} actions={<Badge tone={tones[insight.severity] || 'slate'}>{insight.severity}</Badge>}>
              <p className="text-xs leading-relaxed text-muted"><strong className="text-ink">Evidence. </strong>{insight.evidence}</p>
              <div className="mt-4 flex gap-2 rounded-lg border border-brand-100 bg-brand-50/70 p-3">
                <ArrowUpRight size={15} className="mt-0.5 shrink-0 text-brand-600" />
                <p className="text-xs leading-relaxed text-ink"><strong>Recommended action. </strong>{insight.recommendation}</p>
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
