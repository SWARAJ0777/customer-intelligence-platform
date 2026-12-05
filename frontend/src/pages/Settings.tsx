import { useState } from 'react';
import { Save, Server, Shield } from 'lucide-react';
import { api } from '../lib/api';
import { useFetch } from '../lib/hooks';
import { Badge, Card, DataTable, ErrorState, Loading, useToast } from '../components/ui';
import { number } from '../lib/format';

export default function SettingsPage() {
  const toast = useToast();
  const settings = useFetch<any>('/settings');
  const info = useFetch<any>('/system/info');
  const auth = useFetch<any>('/auth/status');
  const users = useFetch<any[]>('/users');
  const [draft, setDraft] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [newUser, setNewUser] = useState({ username: '', password: '', role: 'analyst' });

  const values = draft || settings.data || {};
  const save = async () => {
    setBusy(true);
    try {
      for (const [key, value] of Object.entries(draft || {})) {
        if (value !== settings.data?.[key]) await api.put(`/settings/${key}`, { value });
      }
      toast.notify('Settings saved. Recalculate dashboards to see updated assumptions.', 'success');
      settings.reload();
    } catch (error: any) { toast.notify(api.message(error), 'error'); }
    finally { setBusy(false); }
  };

  const createUser = async () => {
    try {
      await api.post('/users', newUser);
      toast.notify(`User ${newUser.username} created.`, 'success');
      setNewUser({ username: '', password: '', role: 'analyst' });
      users.reload();
    } catch (error: any) { toast.notify(api.message(error), 'error'); }
  };

  if (settings.loading || info.loading) return <Loading rows={6} />;
  if (settings.error) return <ErrorState message={settings.error} retry={settings.reload} />;

  return (
    <div className="space-y-5">
      <div><h2 className="text-xl font-semibold tracking-tight text-ink">Settings & system</h2><p className="mt-1 text-sm text-muted">Analysis assumptions, environment details and access control.</p></div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="Analysis assumptions" subtitle="Stored per deployment; changing them does not rewrite history">
          <div className="space-y-4">
            <label className="block"><span className="label">Currency symbol</span>
              <input className="input" value={values.currency_symbol || ''} onChange={(event) => setDraft({ ...values, currency_symbol: event.target.value })} /></label>
            <label className="block"><span className="label">Analysis reference date (ISO). Leave empty to use the newest transaction</span>
              <input className="input" placeholder="YYYY-MM-DD" value={values.reference_date || ''} onChange={(event) => setDraft({ ...values, reference_date: event.target.value || null })} /></label>
            <label className="block"><span className="label">Inactivity window (days) for descriptive churn indicator</span>
              <input type="number" min="1" className="input" value={values.inactivity_days || 90} onChange={(event) => setDraft({ ...values, inactivity_days: Number(event.target.value) })} /></label>
            <label className="flex items-center gap-2 text-sm text-ink"><input type="checkbox" className="accent-blue-600" checked={Boolean(values.pseudonymise_customers)}
              onChange={(event) => setDraft({ ...values, pseudonymise_customers: event.target.checked })} /> Pseudonymise customer identifiers in exports</label>
            <button className="btn-primary" disabled={busy} onClick={save}><Save size={15} /> Save settings</button>
          </div>
        </Card>

        <Card title="Runtime environment" subtitle="Reported from the running process; used in performance benchmarks">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-xs">
            {Object.entries(info.data || {}).map(([key, value]) => (
              <div key={key}><dt className="text-muted">{key.replace(/_/g, ' ')}</dt><dd className="mt-0.5 break-words font-medium text-ink">{String(value)}</dd></div>
            ))}
          </dl>
        </Card>
      </div>

      <Card title="Access control" subtitle={auth.data?.enabled ? 'Authentication is enabled' : 'Authentication is disabled in this deployment'}>
        <div className="mb-4"><Badge tone={auth.data?.enabled ? 'green' : 'slate'}>{auth.data?.enabled ? 'enabled' : 'disabled'}</Badge></div>
        <DataTable columns={[
          { key: 'username', label: 'Username' }, { key: 'role', label: 'Role' },
          { key: 'is_active', label: 'Active', render: (row) => row.is_active ? 'Yes' : 'No' },
        ]} rows={users.data || []} pageSize={10} emptyMessage="No users listed." />
        {auth.data?.enabled && (
          <div className="mt-5 flex flex-wrap items-end gap-3 border-t border-line pt-5">
            <label><span className="label">New username</span><input className="input" value={newUser.username} onChange={(event) => setNewUser({ ...newUser, username: event.target.value })} /></label>
            <label><span className="label">Password</span><input type="password" className="input" value={newUser.password} onChange={(event) => setNewUser({ ...newUser, password: event.target.value })} /></label>
            <label><span className="label">Role</span><select className="input" value={newUser.role} onChange={(event) => setNewUser({ ...newUser, role: event.target.value })}><option>analyst</option><option>admin</option><option>viewer</option></select></label>
            <button className="btn-primary" onClick={createUser}><Shield size={15} /> Create user</button>
          </div>
        )}
      </Card>

      <Card title="Engineering notes" subtitle="Honest scope of the current implementation">
        <ul className="space-y-2 text-xs leading-relaxed text-muted">
          <li>• PostgreSQL is selected with APERTURE_DATABASE_URL; SQLite is the default so the app runs without external services.</li>
          <li>• Long jobs use a bounded in-process thread pool with progress and cancellation; Redis is not required at this scale.</li>
          <li>• Clustering is unsupervised. Segment labels come from measured RFM percentile rules and are editable without changing assignments.</li>
          <li>• No generative AI service is required; all insights and recommendations are transparent rules.</li>
        </ul>
      </Card>
    </div>
  );
}
