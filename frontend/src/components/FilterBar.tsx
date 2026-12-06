import { Filter, RotateCcw } from 'lucide-react';
import { useEffect } from 'react';
import { useFilters } from '../lib/filters';

function MultiSelect({ label, value, options, onChange }: {
  label: string; value: string[]; options: string[]; onChange: (next: string[]) => void;
}) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      <select
        className="input min-h-[38px]"
        value={value[0] || ''}
        onChange={(event) => onChange(event.target.value ? [event.target.value] : [])}
      >
        <option value="">All</option>
        {(options || []).slice(0, 500).map((option) => <option key={option} value={option}>{option}</option>)}
      </select>
    </label>
  );
}

export default function FilterBar() {
  const { draft, setDraft, apply, reset, activeCount, options } = useFilters();

  useEffect(() => {
    // Sync date range to the active dataset's observed period when no filters are applied.
    if (options.date_min && !activeCount) {
      setDraft({
        ...draft,
        date_start: String(options.date_min).slice(0, 10),
        date_end: String(options.date_max).slice(0, 10),
      });
    }
  }, [options.date_min, options.date_max, activeCount]);

  const set = (key: keyof typeof draft, value: any) => setDraft({ ...draft, [key]: value });

  return (
    <div className="card mb-5 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-ink"><Filter size={16} className="text-brand-600" /> Dashboard filters</div>
        <div className="flex items-center gap-2">
          <span className="chip">{activeCount} active</span>
          <button className="btn-ghost px-2 py-1 text-xs" onClick={reset}><RotateCcw size={13} /> Reset</button>
          <button className="btn-primary px-3 py-1.5 text-xs" onClick={() => apply()}>Apply filters</button>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        <label className="block"><span className="label">From date</span><input type="date" className="input" value={draft.date_start} onChange={(e) => set('date_start', e.target.value)} /></label>
        <label className="block"><span className="label">To date</span><input type="date" className="input" value={draft.date_end} onChange={(e) => set('date_end', e.target.value)} /></label>
        <MultiSelect label="Category" value={draft.categories} options={options.category || []} onChange={(v) => set('categories', v)} />
        <MultiSelect label="Region" value={draft.regions} options={options.region || []} onChange={(v) => set('regions', v)} />
        <MultiSelect label="Segment" value={draft.segments} options={(options.segment || []).map((s: any) => typeof s === 'object' ? s.label : s)} onChange={(v) => set('segments', v)} />
        <label className="block"><span className="label">Min spend</span><input type="number" min="0" className="input" placeholder="0" value={draft.spending_min} onChange={(e) => set('spending_min', e.target.value)} /></label>
        <label className="block"><span className="label">Max spend</span><input type="number" min="0" className="input" placeholder="Any" value={draft.spending_max} onChange={(e) => set('spending_max', e.target.value)} /></label>
        <label className="block"><span className="label">Min orders</span><input type="number" min="0" className="input" placeholder="0" value={draft.frequency_min} onChange={(e) => set('frequency_min', e.target.value)} /></label>
        <label className="block"><span className="label">Max orders</span><input type="number" min="0" className="input" placeholder="Any" value={draft.frequency_max} onChange={(e) => set('frequency_max', e.target.value)} /></label>
        <label className="block"><span className="label">Max recency (days)</span><input type="number" min="0" className="input" placeholder="Any" value={draft.max_recency_days} onChange={(e) => set('max_recency_days', e.target.value)} /></label>
      </div>
    </div>
  );
}
