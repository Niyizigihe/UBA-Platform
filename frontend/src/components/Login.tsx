import { FormEvent, useState } from 'react';
import { api } from '../lib/api';

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('admin12345');
  const [error, setError] = useState('');

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    const body = new URLSearchParams();
    body.set('username', username);
    body.set('password', password);
    try {
      const response = await api.post('/auth/login', body, {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' }
      });
      localStorage.setItem('uba_token', response.data.access_token);
      window.dispatchEvent(new Event('uba_login'));
      onLogin();
    } catch {
      setError('Login failed');
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-md border border-line bg-white p-5 shadow-sm">
        <h1 className="text-lg font-semibold">UBA Platform</h1>
        <div className="mt-4 space-y-3">
          <label className="block text-sm">
            Username
            <input className="mt-1 block w-full rounded border border-line px-3 py-2" value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label className="block text-sm">
            Password
            <input className="mt-1 block w-full rounded border border-line px-3 py-2" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && <div className="text-sm text-red-600">{error}</div>}
          <button className="w-full rounded bg-ink px-3 py-2 text-white">Sign in</button>
        </div>
      </form>
    </div>
  );
}
