import { lazy, Suspense, useEffect, useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import { Loading, ToastProvider } from './components/ui';
import { api } from './lib/api';
import { FilterProvider } from './lib/filters';
import Login from './pages/Login';

// Split the dashboard pages into their own chunks so the shell starts quickly
// and chart-heavy code (Recharts) only loads on pages that need it.
const Overview = lazy(() => import('./pages/Overview'));
const Datasets = lazy(() => import('./pages/Datasets'));
const Quality = lazy(() => import('./pages/Quality'));
const Customers = lazy(() => import('./pages/Customers'));
const Segmentation = lazy(() => import('./pages/Segmentation'));
const Classify = lazy(() => import('./pages/Classify'));
const Bulk = lazy(() => import('./pages/Bulk'));
const Lifecycle = lazy(() => import('./pages/Lifecycle'));
const Insights = lazy(() => import('./pages/Insights'));
const Predictive = lazy(() => import('./pages/Predictive'));
const Simulation = lazy(() => import('./pages/Simulation'));
const Models = lazy(() => import('./pages/Models'));
const Reports = lazy(() => import('./pages/Reports'));
const SettingsPage = lazy(() => import('./pages/Settings'));

function Gate({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<'loading' | 'ok' | 'login'>('loading');
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const status = await api.get<{ enabled: boolean }>('/auth/status');
        if (!status.enabled) { if (alive) setState('ok'); return; }
        if (!localStorage.getItem('aperture_token')) { if (alive) setState('login'); return; }
        await api.get('/auth/me');
        if (alive) setState('ok');
      } catch {
        if (alive) setState('login');
      }
    })();
    return () => { alive = false; };
  }, []);
  if (state === 'loading') return <div className="flex min-h-screen items-center justify-center text-sm text-muted">Starting application…</div>;
  if (state === 'login') return <Login />;
  return <>{children}</>;
}

export default function App() {
  return (
    <ToastProvider>
      <Gate>
        <FilterProvider>
          <Suspense fallback={<div className="p-8"><Loading rows={5} /></div>}>
            <Routes>
              <Route element={<Layout />}>
                <Route index element={<Overview />} />
                <Route path="datasets" element={<Datasets />} />
                <Route path="quality" element={<Quality />} />
                <Route path="customers" element={<Customers />} />
                <Route path="segmentation" element={<Segmentation />} />
                <Route path="classify" element={<Classify />} />
                <Route path="bulk" element={<Bulk />} />
                <Route path="lifecycle" element={<Lifecycle />} />
                <Route path="insights" element={<Insights />} />
                <Route path="predictive" element={<Predictive />} />
                <Route path="simulation" element={<Simulation />} />
                <Route path="models" element={<Models />} />
                <Route path="reports" element={<Reports />} />
                <Route path="settings" element={<SettingsPage />} />
              </Route>
              <Route path="login" element={<Login />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </FilterProvider>
      </Gate>
    </ToastProvider>
  );
}
