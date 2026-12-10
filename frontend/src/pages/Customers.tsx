import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import FilterBar from '../components/FilterBar';
import { Card, DataTable, EmptyState, ErrorState, Loading, NoDatasetState } from '../components/ui';
import { useFetch } from '../lib/hooks';
import { useFilters } from '../lib/filters';
import { money, number, percent } from '../lib/format';

const chartTooltip = { borderRadius: 10, border: '1px solid #E6EAF2', fontSize: 12 };

export default function Customers() {
  const { query, activeDataset, datasetsLoading, datasetsError, refresh } = useFilters();
  const dashboard = useFetch<any>(activeDataset ? '/analytics/dashboard' : null, query);
  const customers = useFetch<any>(activeDataset ? '/analytics/customers' : null, { ...query, limit: 100, sort: 'monetary', order: 'desc' });

  if (datasetsLoading || (activeDataset && dashboard.loading)) return <Loading rows={6} />;
  if (datasetsError && !activeDataset) return <ErrorState message={datasetsError} retry={refresh} />;
  if (!activeDataset) return <NoDatasetState onImported={refresh} />;
  if (dashboard.error) return <ErrorState message={dashboard.error} retry={dashboard.reload} />;
  if (dashboard.data?.empty) return <><FilterBar /><EmptyState title="No customers match these filters" message={dashboard.data.message} /></>;

  const charts = dashboard.data?.charts || {};
  const columns = (customers.data?.columns || []).filter((column: string) => !['lines'].includes(column));
  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">Customer analytics</h2><p className="mt-1 text-sm text-muted">RFM and behavioural features computed per customer from the filtered transactions.</p></div>
      <FilterBar />

      <div className="grid gap-5 xl:grid-cols-3">
        <Card title="Recency distribution" subtitle="Days since last purchase">
          <div className="h-[220px]"><ResponsiveContainer width="100%" height="100%">
            <BarChart data={charts.recency_distribution || []}><CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
              <XAxis dataKey="bin" tick={{ fontSize: 9, fill: '#64748B' }} interval={1} angle={-25} height={55} />
              <YAxis tick={{ fontSize: 10, fill: '#64748B' }} /><Tooltip contentStyle={chartTooltip} />
              <Bar dataKey="count" fill="#3B82F6" radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer></div>
        </Card>
        <Card title="Purchase frequency" subtitle="Distinct orders per customer">
          <div className="h-[220px]"><ResponsiveContainer width="100%" height="100%">
            <BarChart data={charts.frequency_distribution || []}><CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
              <XAxis dataKey="bin" tick={{ fontSize: 9, fill: '#64748B' }} interval={1} angle={-25} height={55} />
              <YAxis tick={{ fontSize: 10, fill: '#64748B' }} /><Tooltip contentStyle={chartTooltip} />
              <Bar dataKey="count" fill="#0D9488" radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer></div>
        </Card>
        <Card title="Monetary distribution" subtitle="Net revenue per customer">
          <div className="h-[220px]"><ResponsiveContainer width="100%" height="100%">
            <BarChart data={charts.monetary_distribution || []}><CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
              <XAxis dataKey="bin" tick={{ fontSize: 9, fill: '#64748B' }} interval={1} angle={-25} height={55} />
              <YAxis tick={{ fontSize: 10, fill: '#64748B' }} /><Tooltip contentStyle={chartTooltip} />
              <Bar dataKey="count" fill="#8B5CF6" radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer></div>
        </Card>
      </div>

      <Card title="Revenue concentration" subtitle="Cumulative share of revenue by customer rank">
        <div className="h-[200px]"><ResponsiveContainer width="100%" height="100%">
          <BarChart data={(charts.concentration || []).filter((_: any, index: number) => index % 2 === 0)}>
            <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" vertical={false} />
            <XAxis dataKey="rank" tick={{ fontSize: 10, fill: '#64748B' }} />
            <YAxis tickFormatter={(value) => percent(value, 0)} tick={{ fontSize: 10, fill: '#64748B' }} />
            <Tooltip contentStyle={chartTooltip} formatter={(value: any) => percent(Number(value))} />
            <Bar dataKey="cumulative_share" fill="#2563EB" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer></div>
      </Card>

      <Card title="Customer-level feature table" subtitle={`${number(customers.data?.total)} customers · searchable and sortable`} bodyClass="p-0">
        {customers.loading ? <div className="p-5"><Loading rows={5} /></div> : (
          <div className="p-5"><DataTable
            columns={columns.map((column: string) => ({
              key: column, label: column.replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase()),
              render: (row: any) => {
                const value = row[column];
                if (column === 'monetary' || column === 'aov' || column === 'profit_total') return money(value);
                if (typeof value === 'number') return number(value, value % 1 === 0 ? 0 : 2);
                return String(value ?? '—');
              },
            }))}
            rows={customers.data?.rows || []} pageSize={12} searchKeys={['customer', 'segment']}
            emptyMessage="No customers match the current filters."
          /></div>
        )}
      </Card>
    </div>
  );
}
