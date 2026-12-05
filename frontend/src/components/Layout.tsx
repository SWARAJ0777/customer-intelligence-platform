import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  BarChart3, Boxes, Cpu, Database, FileBarChart, LayoutDashboard, Lightbulb,
  LogOut, Menu, Repeat2, Settings, ShieldCheck, SlidersHorizontal, UploadCloud,
  UserPlus, Users, X,
} from 'lucide-react';
import { useFilters } from '../lib/filters';
import { Badge } from './ui';

const navigation = [
  { group: 'Overview', items: [{ path: '/', label: 'Executive Overview', icon: LayoutDashboard }] },
  { group: 'Data', items: [
    { path: '/datasets', label: 'Dataset Upload & Management', icon: Database },
    { path: '/quality', label: 'Data Quality & Exploration', icon: ShieldCheck },
  ] },
  { group: 'Customer intelligence', items: [
    { path: '/customers', label: 'Customer Analytics', icon: Users },
    { path: '/segmentation', label: 'Customer Segmentation', icon: Boxes },
    { path: '/classify', label: 'New Customer Classification', icon: UserPlus },
    { path: '/bulk', label: 'Bulk Customer Assignment', icon: UploadCloud },
    { path: '/lifecycle', label: 'Lifecycle & Retention', icon: Repeat2 },
  ] },
  { group: 'Strategy', items: [
    { path: '/insights', label: 'Business Insights', icon: Lightbulb },
    { path: '/simulation', label: 'Scenario Simulation', icon: SlidersHorizontal },
  ] },
  { group: 'Governance', items: [
    { path: '/models', label: 'Model Performance & Monitoring', icon: Cpu },
    { path: '/reports', label: 'Reports & Export', icon: FileBarChart },
    { path: '/settings', label: 'Settings', icon: Settings },
  ] },
];

const titles: Record<string, string> = Object.fromEntries(navigation.flatMap((group) => group.items).map((item) => [item.path, item.label]));

export default function Layout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const { activeDataset, refresh } = useFilters();
  const title = titles[location.pathname] || 'Overview';

  const signOut = () => {
    localStorage.removeItem('aperture_token');
    window.location.href = '/login';
  };

  return (
    <div className="min-h-screen bg-canvas">
      <button className="fixed left-4 top-4 z-50 rounded-lg border border-line bg-white p-2 shadow-soft lg:hidden" onClick={() => setOpen(!open)} aria-label="Toggle navigation">
        {open ? <X size={18} /> : <Menu size={18} />}
      </button>

      <aside className={`fixed inset-y-0 left-0 z-40 w-[264px] transform border-r border-line bg-white transition-transform duration-200 lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-16 items-center gap-3 border-b border-line px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-white"><BarChart3 size={19} /></div>
          <div>
            <div className="text-sm font-bold tracking-tight text-ink">Aperture</div>
            <div className="text-[10px] uppercase tracking-wider text-muted">Customer Intelligence</div>
          </div>
        </div>
        <nav className="h-[calc(100vh-4rem)] overflow-y-auto px-3 py-4" aria-label="Main navigation">
          {navigation.map((group) => (
            <div key={group.group} className="mb-4">
              <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-[.12em] text-slate-400">{group.group}</p>
              <div className="space-y-0.5">
                {group.items.map((item) => (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    end={item.path === '/'}
                    onClick={() => setOpen(false)}
                    className={({ isActive }) => `flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] transition ${isActive ? 'bg-brand-50 font-semibold text-brand-700' : 'text-slate-600 hover:bg-slate-50 hover:text-ink'}`}
                  >
                    <item.icon size={16} className="shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
        <div className="border-t border-line p-3">
          <button className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-[13px] text-muted hover:bg-slate-50" onClick={signOut}>
            <LogOut size={15} /> Sign out
          </button>
        </div>
      </aside>

      {open && <div className="fixed inset-0 z-30 bg-slate-900/30 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="lg:pl-[264px]">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-line bg-white/90 px-5 backdrop-blur">
          <div className="flex items-center gap-3 pl-12 lg:pl-0">
            <h1 className="text-base font-semibold text-ink">{title}</h1>
            <Badge tone={activeDataset ? 'green' : 'amber'}>{activeDataset ? activeDataset.name : 'No active dataset'}</Badge>
          </div>
          <div className="flex items-center gap-2">
            <button className="btn-secondary px-3 py-1.5 text-xs" onClick={refresh}>Refresh data</button>
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-50 text-xs font-bold text-brand-700">AP</div>
          </div>
        </header>
        <main className="mx-auto max-w-[1600px] px-5 py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
