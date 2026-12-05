import { useState } from 'react';
import { BarChart3 } from 'lucide-react';
import { api } from '../lib/api';

export default function Login() {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const result = await api.post<{ access_token: string }>('/auth/login', { username, password });
      localStorage.setItem('aperture_token', result.access_token);
      window.location.href = '/';
    } catch (err: any) {
      setError(api.message(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-xl border border-line bg-white p-7 shadow-soft">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-600 text-white"><BarChart3 size={20} /></div>
          <div><h1 className="text-lg font-bold text-ink">Aperture</h1><p className="text-xs text-muted">Customer Intelligence Platform</p></div>
        </div>
        <label className="label">Username</label>
        <input className="input mb-4" value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" />
        <label className="label">Password</label>
        <input className="input" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" />
        {error && <p className="mt-3 rounded-lg bg-red-50 p-2 text-xs text-red-700">{error}</p>}
        <button className="btn-primary mt-6 w-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </div>
  );
}
