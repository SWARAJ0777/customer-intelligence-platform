import { Link } from 'react-router-dom';
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { Activity, DollarSign, Layers3, Repeat2, Users } from 'lucide-react';
import FilterBar from '../components/FilterBar';
import { Card, EmptyState, ErrorState, KpiCard, Loading, Badge, NoDatasetState } from '../components/ui';
import { useFetch } from '../lib/hooks';
import { useFilters } from '../lib/filters';
import { money, number, percent, shortDate } from '../lib/format';

const PALETTE = ['#2563EB', '#0D9488', '#F59E0B', '#8B5CF6', '#EC4899', '#14B8A6', '#F97316', '#64748B'];
const tooltip = { borderRadius: 10, border: '1px solid #E6EAF2', fontSize: 12 };

export default function Overview() {
  const { query, activeDataset, datasetsLoading, datasetsError, refresh } = useFilters();
  const { data, loading, error, reload } = useFetch<any>(activeDataset ? '/analytics/dashboard' : null, query);
  const insights = useFetch<any>(activeDataset ? '/insights' : null, query);

  if (datasetsLoading || (activeDataset && loading)) return <div className="space-y-5"><Loading /><Loading rows={6} /></div>;
  if (datasetsError && !activeDataset) return <ErrorState message={datasetsError} retry={refresh} />;
  if (!activeDataset) return <NoDatasetState onImported={refresh} />;
  if (error) return <ErrorState message={error} retry={reload} />;
  if (!data || data.empty) return <><FilterBar /><EmptyState title="No data matches these filters" message={data?.message || 'Upload and prepare a dataset to see the dashboard.'} /></>;

  const charts = data.charts || {};
  const kpis = data.kpis || {};
  const segments = charts.segment_distribution || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink">Executive overview</h2>
          <p className="mt-1 text-sm text-muted">
            {activeDataset?.name || 'No dataset'} · {data.analysis_period?.start ? `${shortDate(data.analysis_period.start)} – ${shortDate(data.analysis_period.end)}` : 'No date range'} · reference date {shortDate(data.analysis_period?.reference_date)}
          </p>
        </div>
        <Badge tone={data.model ? 'green' : 'amber'}>{data.model ? `Model ${data.model.version}` : 'No active model'}</Badge>
      </div>

      <FilterBar />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        <KpiCard label="Total customers" value={number(kpis.total_customers)} icon={Users} />
        <KpiCard label="Customer segments" value={number(kpis.total_segments)} icon={Layers3} tone="teal" />
        <KpiCard label="Total revenue" value={money(kpis.total_revenue, kpis.currency)} icon={DollarSign} />
        <KpiCard label="Avg customer value" value={money(kpis.avg_customer_value, kpis.currency)} icon={Activity} tone="teal" />
        <KpiCard label="Avg order value" value={money(kpis.average_order_value, kpis.currency)} icon={DollarSign} />
        <KpiCard label="Repeat customers" value={percent(kpis.repeat_customer_rate)} icon={Repeat2} tone="amber" />
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card title="Revenue trend" subtitle="Monthly revenue from filtered transactions" className="xl:col-span-2" bodyClass="h-[310px]">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={charts.revenue_trend || []} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <defs><linearGradient id="revenueFill" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#3B82F6" stopOpacity={0.28} /><stop offset="95%" stopColor="#3B82F6" stopOpacity={0.02} /></linearGradient></defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
              <XAxis dataKey="Period Label" tick={{ fontSize: 11, fill: '#64748B' }} tickLine={false} axisLine={false} />
              <YAxis tickFormatter={(v) => money(v, kpis.currency)} tick={{ fontSize: 11, fill: '#64748B' }} tickLine={false} axisLine={false} width={58} />
              <Tooltip contentStyle={tooltip} formatter={(v: any) => [money(Number(v), kpis.currency), 'Revenue']} />
              <Area type="monotone" dataKey="Revenue" stroke="#2563EB" strokeWidth={2} fill="url(#revenueFill)" />
            </AreaChart>
          </ResponsiveContainer>
        </Card>

        <Card title="Segment distribution" subtitle="Customers by assigned segment">
          <div className="h-[230px]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={segments} dataKey="customers" nameKey="segment" innerRadius={52} outerRadius={82} paddingAngle={2}>
                  {segments.map((_: any, index: number) => <Cell key={index} fill={PALETTE[index % PALETTE.length]} />)}
                </Pie>
                <Tooltip contentStyle={tooltip} />
                <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="Revenue contribution by segment" subtitle="Share of filtered revenue">
          <div className="h-[260px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={segments} layout="vertical" margin={{ left: 10, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" horizontal={false} />
                <XAxis type="number" tickFormatter={(v) => money(v, kpis.currency)} tick={{ fontSize: 11, fill: '#64748B' }} />
                <YAxis type="category" dataKey="segment" width={140} tick={{ fontSize: 11, fill: '#64748B' }} />
                <Tooltip contentStyle={tooltip} formatter={(v: any) => money(Number(v), kpis.currency)} />
                <Bar dataKey="revenue" fill="#0D9488" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Category performance" subtitle="Top categories by revenue">
          <div className="h-[260px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={(charts.category_revenue || []).slice(0, 8)}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} interval={0} angle={-20} height={60} />
                <YAxis tickFormatter={(v) => money(v, kpis.currency)} tick={{ fontSize: 11, fill: '#64748B' }} width={58} />
                <Tooltip contentStyle={tooltip} formatter={(v: any) => money(Number(v), kpis.currency)} />
                <Bar dataKey="revenue" fill="#2563EB" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card title="Insights preview" subtitle="Rule-based findings from the current selection" actions={<Link className="text-xs font-medium text-brand-600 hover:underline" to="/insights">View all →</Link>}>
        {insights.loading ? <Loading rows={3} /> : (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {(insights.data?.insights || []).slice(0, 6).map((item: any) => (
              <div key={item.key} className="rounded-lg border border-line bg-slate-50/60 p-3.5">
                <div className="text-[13px] font-semibold text-ink">{item.title}</div>
                <p className="mt-1.5 text-xs leading-relaxed text-muted">{item.evidence}</p>
              </div>
            ))}
            {!insights.data?.insights?.length && <p className="text-sm text-muted">No insights available for the current filters.</p>}
          </div>
        )}
      </Card>
    </div>
  );
}
