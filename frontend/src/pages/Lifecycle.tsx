import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import FilterBar from '../components/FilterBar';
import { Card, EmptyState, ErrorState, Loading, NoDatasetState } from '../components/ui';
import { useFetch } from '../lib/hooks';
import { useFilters } from '../lib/filters';
import { number, percent } from '../lib/format';

export default function Lifecycle() {
  const { query, activeDataset, datasetsLoading, datasetsError, refresh } = useFilters();
  const { data, loading, error, reload } = useFetch<any>(activeDataset ? '/lifecycle' : null, query);
  if (datasetsLoading || (activeDataset && loading)) return <Loading rows={6} />;
  if (datasetsError && !activeDataset) return <ErrorState message={datasetsError} retry={refresh} />;
  if (!activeDataset) return <NoDatasetState onImported={refresh} />;
  if (error) return <ErrorState message={error} retry={reload} />;
  if (!data || data.empty) return <><FilterBar /><EmptyState title="No customers match these filters" message={data?.message} /></>;

  const summary = data.repeat_summary || {};
  const months = data.cohort_months || [];
  const cohorts = data.cohorts || [];

  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">Customer lifecycle & retention</h2><p className="mt-1 text-sm text-muted">Descriptive acquisition, cohort and repeat-purchase analysis grounded in transaction history.</p></div>
      <FilterBar />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[
          ['One-time customers', number(summary.one_time_customers)],
          ['Repeat customers', number(summary.repeat_customers)],
          ['Repeat rate', percent(summary.repeat_rate)],
          ['Revenue from repeat buyers', percent(summary.repeat_revenue_share)],
        ].map(([label, value]) => <div key={label} className="card p-5"><div className="text-xs text-muted">{label}</div><div className="mt-2 text-2xl font-semibold text-ink">{value}</div></div>)}
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="Active customers by month" subtitle="Distinct purchasing customers per calendar month">
          <div className="h-[260px]"><ResponsiveContainer width="100%" height="100%">
            <BarChart data={data.acquisition || []}><CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
              <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#64748B' }} angle={-20} height={48} />
              <YAxis tick={{ fontSize: 10, fill: '#64748B' }} /><Tooltip contentStyle={{ borderRadius: 10, fontSize: 12 }} />
              <Bar dataKey="active_customers" fill="#2563EB" radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer></div>
        </Card>
        <Card title="Repeat purchase distribution" subtitle="Customers grouped by number of orders">
          <div className="h-[260px]"><ResponsiveContainer width="100%" height="100%">
            <BarChart data={data.frequency_buckets || []}><CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
              <XAxis dataKey="bucket" tick={{ fontSize: 10, fill: '#64748B' }} /><YAxis tick={{ fontSize: 10, fill: '#64748B' }} />
              <Tooltip contentStyle={{ borderRadius: 10, fontSize: 12 }} />
              <Bar dataKey="customers" fill="#0D9488" radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer></div>
        </Card>
      </div>

      <Card title="Cohort retention" subtitle="Share of each acquisition cohort purchasing again in subsequent months" bodyClass="p-0">
        {cohorts.length ? <div className="overflow-auto p-5"><table className="min-w-full border-collapse text-xs">
          <thead><tr><th className="table-head sticky left-0 z-10">Cohort</th><th className="table-head">Size</th>{months.map((month: string) => <th key={month} className="table-head text-center">{month.slice(1)}</th>)}</tr></thead>
          <tbody>{cohorts.map((cohort: any) => (
            <tr key={cohort.cohort}>
              <td className="table-cell sticky left-0 bg-white font-medium">{cohort.cohort}</td>
              <td className="table-cell">{cohort.size}</td>
              {months.map((month: string) => {
                const rate = Number(cohort[`r${month.slice(1)}`] || 0);
                return <td key={month} className="table-cell text-center" title={percent(rate)}>
                  <span className="inline-block w-12 rounded px-1 py-0.5" style={{ background: `rgba(37,99,235,${Math.min(0.85, rate)})`, color: rate > 0.45 ? 'white' : '#0F172A' }}>{percent(rate, 0)}</span>
                </td>;
              })}
            </tr>
          ))}</tbody>
        </table></div> : <div className="p-5"><EmptyState title="No cohorts available" message="Cohort analysis requires a mapped date column." /></div>}
      </Card>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="Inactivity indicator" subtitle="Descriptive only — not a churn prediction">
          <div className="flex items-center gap-4"><div className="text-3xl font-semibold text-amber-600">{percent(data.churn_indicator?.inactive_share)}</div>
            <div className="text-xs leading-relaxed text-muted">{number(data.churn_indicator?.inactive_customers)} customers have not purchased for more than {data.churn_indicator?.inactivity_window_days} days.</div></div>
          <p className="mt-4 rounded-lg bg-amber-50 p-3 text-xs leading-relaxed text-amber-800">{data.churn_indicator?.interpretation}</p>
          <p className="mt-2 text-[11px] text-muted">Basis: {data.churn_indicator?.basis}</p>
        </Card>
        <Card title="Observed lifetime & value extrapolation" subtitle="Explicitly descriptive, not a predictive CLV model">
          <div className="grid grid-cols-2 gap-4">
            <div><div className="text-xs text-muted">Median observed lifetime</div><div className="mt-1 text-xl font-semibold text-ink">{number(data.lifetime?.median_observed_lifetime_days)} days</div></div>
            <div><div className="text-xs text-muted">Estimated 12-month value</div><div className="mt-1 text-xl font-semibold text-ink">{data.lifetime?.estimated_12_month_value === null ? '—' : number(data.lifetime?.estimated_12_month_value, 2)}</div></div>
          </div>
          <p className="mt-4 text-xs leading-relaxed text-muted">{data.lifetime?.method} Data span: {number(data.lifetime?.data_span_days)} days.</p>
        </Card>
      </div>
    </div>
  );
}
