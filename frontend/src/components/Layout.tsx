import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  BarChart3, Boxes, BrainCircuit, Cpu, Database, FileBarChart, LayoutDashboard, Lightbulb,
  LogOut, Menu, Repeat2, Settings, ShieldCheck, SlidersHorizontal, UploadCloud,
  UserPlus, Users, X,
} from 'lucide-react';
import { useFilters } from '../lib/filters';
import { useFetch } from '../lib/hooks';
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
    { path: '/predictive', label: 'Predictive Analytics & AI', icon: BrainCircuit },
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
  const authStatus = useFetch<{ enabled: boolean }>('/auth/status');
  const title = titles[location.pathname] || 'Overview';

  const signOut = () => {
    localStorage.removeItem('aperture_token');
    window.location.href = '/login';
  };

  return (
    <div className="min-h-screen bg-canvas">
      <button className="fixed left-4 top-3.5 z-50 rounded-lg border border-line bg-white p-2 shadow-soft lg:hidden" onClick={() => setOpen(!open)} aria-label="Toggle navigation">
        {open ? <X size={18} /> : <Menu size={18} />}
      </button>

      <aside className={`fixed inset-y-0 left-0 z-40 flex w-[264px] transform flex-col border-r border-line bg-white transition-transform duration-200 lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-16 shrink-0 items-center gap-3 border-b border-line px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-600 to-brand-700 text-white shadow-sm shadow-brand-600/25"><BarChart3 size={19} /></div>
          <div>
            <div className="text-sm font-bold tracking-tight text-ink">Aperture</div>
            <div className="text-[10px] uppercase tracking-wider text-muted">Customer Intelligence</div>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 py-4" aria-label="Main navigation">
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
                    className={({ isActive }) => `flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] transition duration-150 ${isActive ? 'bg-brand-50/90 font-semibold text-brand-700 ring-1 ring-brand-100' : 'text-slate-600 hover:bg-slate-50 hover:text-ink'}`}
                  >
                    <item.icon size={16} className="shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
        {authStatus.data?.enabled && (
          <div className="shrink-0 border-t border-line p-3">
            <button className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-[13px] text-muted hover:bg-slate-50 hover:text-ink" onClick={signOut}>
              <LogOut size={15} /> Sign out
            </button>
          </div>
        )}
      </aside>

      {open && <div className="fixed inset-0 z-30 bg-slate-900/30 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="lg:pl-[264px]">
        <header className="sticky top-0 z-20 flex min-h-16 items-center justify-between gap-3 border-b border-line/80 bg-white/80 px-4 py-2 backdrop-blur-md sm:px-5">
          <div className="flex min-w-0 items-center gap-2.5 pl-12 lg:pl-0">
            <h1 className="truncate text-sm font-semibold text-ink sm:text-base">{title}</h1>
            <span className="hidden sm:inline-flex">
              <Badge tone={activeDataset ? 'green' : 'amber'}>{activeDataset ? activeDataset.name : 'No active dataset'}</Badge>
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button className="btn-secondary px-2.5 py-1.5 text-xs sm:px-3" onClick={refresh}>
              <span className="sm:hidden">Refresh</span>
              <span className="hidden sm:inline">Refresh data</span>
            </button>
            <div className="hidden h-8 w-8 items-center justify-center rounded-full bg-brand-50 text-xs font-bold text-brand-700 sm:flex">AP</div>
          </div>
        </header>
        <main className="mx-auto max-w-[1600px] px-4 py-5 sm:px-5 sm:py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
