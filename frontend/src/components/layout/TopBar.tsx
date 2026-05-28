import { formatDistanceToNow } from 'date-fns';
import { formatInTimeZone } from 'date-fns-tz';
import { Bell, KeyRound, LogOut, Moon, Radio, Settings, Shield, Sun, UserCircle } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { changePassword, getAlerts, getCurrentUser, getSettings, updateCurrentUser } from '../../lib/api';
import { formatKigali } from '../../lib/timeUtils';
import { useAppStore } from '../../store/useAppStore';
import { useWS } from '../../providers/WebSocketProvider';
import { useTheme } from '../ThemeProvider';
import { useClickOutside } from '../../hooks/useClickOutside';

export default function TopBar() {
  const lastUpdated = useAppStore((s) => s.lastUpdated);
  const { isConnected, reconnectAttempt } = useWS();
  const [now, setNow] = useState(new Date());
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [userOpen, setUserOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [passwordOpen, setPasswordOpen] = useState(false);
  const alertsRef = useRef<HTMLDivElement>(null);
  const userRef = useRef<HTMLDivElement>(null);
  const { theme, toggleTheme } = useTheme();
  const settings = useQuery({ queryKey: ['settings-lite'], queryFn: getSettings, staleTime: 60_000, refetchInterval: 30_000 });
  const alerts = useQuery({ queryKey: ['alert-count'], queryFn: () => getAlerts({ status: 'open' }), staleTime: 10_000, refetchInterval: 30_000 });
  const me = useQuery({ queryKey: ['auth', 'me'], queryFn: getCurrentUser, staleTime: 60_000 });
  const updateMe = useMutation({ mutationFn: updateCurrentUser, onSuccess: () => me.refetch() });
  const password = useMutation({ mutationFn: changePassword });
  useClickOutside(alertsRef, () => setAlertsOpen(false));
  useClickOutside(userRef, () => setUserOpen(false));

  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const timezone = settings.data?.timezone || 'Africa/Kigali';
  const alertCount = alerts.data?.length || 0;
  const criticalAlerts = (alerts.data || []).filter((alert: any) => alert.severity === 'critical').slice(0, 5);

  return (
    <>
      <header className="sticky top-0 z-10 flex h-14 items-center justify-between border-b border-gray-200 bg-white px-4 text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100">
        <div className="flex items-center gap-4 text-sm">
          <span className="flex items-center gap-2 font-semibold"><Shield size={20} /> UBA Platform</span>
          <span className="flex items-center gap-2 font-mono text-gray-600 dark:text-gray-400">
            <Radio size={14} className={isConnected ? 'text-green-500' : 'text-red-500'} />
            {formatInTimeZone(now, timezone, 'EEE dd MMM yyyy  HH:mm:ss')}
          </span>
          <span className="text-gray-600 dark:text-gray-400">Last update: {lastUpdated ? `${formatDistanceToNow(new Date(lastUpdated))} ago` : 'waiting'}</span>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <span className={`flex items-center gap-1 rounded-full px-2 py-1 text-xs ${isConnected ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' : 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400'}`}>
            <span className={`h-2 w-2 rounded-full ${isConnected ? 'animate-pulse bg-green-500' : 'bg-orange-500'}`} />
            {isConnected ? 'Live' : `Reconnecting${reconnectAttempt ? ` ${reconnectAttempt}` : ''}`}
          </span>
          <div ref={alertsRef} className="relative">
          <button className="relative rounded border border-gray-300 p-2 dark:border-gray-600" title="Open alerts" onClick={() => setAlertsOpen((value) => !value)}>
            <Bell size={16} />
            {criticalAlerts.length > 0 && <span className="absolute -right-1 -top-1 rounded-full bg-red-600 px-1.5 text-[10px] font-bold text-white">{criticalAlerts.length}</span>}
          </button>
          {alertsOpen && <div className="absolute right-0 top-10 z-40 w-80 rounded border border-line bg-white p-3 text-sm shadow dark:border-darkLine dark:bg-darkCard">
            <div className="mb-2 font-medium">Critical alerts</div>
            {criticalAlerts.length === 0 ? <div className="text-slate-500">No critical alerts</div> : criticalAlerts.map((alert: any) => <div key={alert.alert_id} className="border-b border-line py-2 dark:border-darkLine"><div className="font-medium">{alert.rule_name}</div><div className="text-xs text-slate-500">{formatKigali(alert.triggered_at)}</div></div>)}
            <a className="mt-2 block text-blue-600" href="/threats">View all threats</a>
          </div>}
          </div>
          <button className="rounded border border-gray-300 p-2 dark:border-gray-600" onClick={toggleTheme} title="Toggle theme">
            {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <div ref={userRef} className="relative">
          <button className="flex items-center gap-2 rounded-full bg-gray-100 px-2 py-1 dark:bg-gray-800" onClick={() => setUserOpen((value) => !value)}><UserCircle size={16} /> {me.data?.username || 'admin'}</button>
          {userOpen && <div className="absolute right-0 top-10 z-40 w-56 rounded border border-line bg-white p-2 text-sm shadow dark:border-darkLine dark:bg-darkCard">
            <div className="border-b border-line px-2 py-2 dark:border-darkLine"><div className="font-medium">{me.data?.username || 'admin'}</div><div className="text-xs text-slate-500">{me.data?.email || 'admin@localhost'}</div></div>
            <button className="flex w-full items-center gap-2 px-2 py-2 text-left hover:bg-gray-100 dark:hover:bg-gray-800" onClick={() => { setProfileOpen(true); setUserOpen(false); }}><UserCircle size={14} /> My Profile</button>
            <button className="flex w-full items-center gap-2 px-2 py-2 text-left hover:bg-gray-100 dark:hover:bg-gray-800" onClick={() => { setPasswordOpen(true); setUserOpen(false); }}><KeyRound size={14} /> Change Password</button>
            <a className="flex w-full items-center gap-2 px-2 py-2 hover:bg-gray-100 dark:hover:bg-gray-800" href="/settings"><Settings size={14} /> Settings</a>
            <button className="flex w-full items-center gap-2 px-2 py-2 text-left text-red-600 hover:bg-gray-100 dark:text-red-400 dark:hover:bg-gray-800" onClick={() => { localStorage.removeItem('uba_token'); window.location.reload(); }}><LogOut size={14} /> Logout</button>
          </div>}
          </div>
          <button className="flex items-center gap-1 rounded border border-gray-300 px-3 py-1 text-red-600 dark:border-gray-600 dark:text-red-400" onClick={() => { localStorage.removeItem('uba_token'); window.location.reload(); }}>
            <LogOut size={14} /> Logout
          </button>
        </div>
      </header>
      {profileOpen && <ProfileModal user={me.data} saving={updateMe.isPending} onClose={() => setProfileOpen(false)} onSave={(payload) => updateMe.mutate(payload)} />}
      {passwordOpen && <PasswordModal saving={password.isPending} error={(password.error as any)?.response?.data?.detail} success={password.isSuccess} onClose={() => setPasswordOpen(false)} onSave={(payload) => password.mutate(payload)} />}
    </>
  );
}

function ProfileModal({ user, saving, onClose, onSave }: { user: any; saving: boolean; onClose: () => void; onSave: (payload: any) => void }) {
  const [email, setEmail] = useState(user?.email || '');
  const [displayName, setDisplayName] = useState(user?.display_name || '');
  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-gray-900/50 dark:bg-black/70"><div className="w-full max-w-md rounded-lg border border-gray-200 bg-white p-5 shadow-xl dark:border-gray-700 dark:bg-gray-900"><h2 className="font-semibold text-gray-900 dark:text-gray-100">My Profile</h2><div className="mt-3 space-y-3 text-sm"><div>Username: <strong>{user?.username}</strong></div><div>Role: <strong>{user?.role}</strong></div><label>Email<input className="mt-1 block w-full rounded border border-gray-300 bg-white px-3 py-2 dark:border-gray-600 dark:bg-gray-800" value={email} onChange={(e) => setEmail(e.target.value)} /></label><label>Display name<input className="mt-1 block w-full rounded border border-gray-300 bg-white px-3 py-2 dark:border-gray-600 dark:bg-gray-800" value={displayName} onChange={(e) => setDisplayName(e.target.value)} /></label></div><div className="mt-4 flex justify-end gap-2"><button className="rounded border px-3 py-2" onClick={onClose}>Close</button><button className="rounded bg-blue-600 px-3 py-2 text-white disabled:opacity-50" disabled={saving} onClick={() => onSave({ email, display_name: displayName })}>Save</button></div></div></div>;
}

function PasswordModal({ saving, error, success, onClose, onSave }: { saving: boolean; error?: string; success: boolean; onClose: () => void; onSave: (payload: any) => void }) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const mismatch = next && confirm && next !== confirm;
  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-gray-900/50 dark:bg-black/70"><div className="w-full max-w-md rounded-lg border border-gray-200 bg-white p-5 shadow-xl dark:border-gray-700 dark:bg-gray-900"><h2 className="font-semibold text-gray-900 dark:text-gray-100">Change Password</h2><div className="mt-3 space-y-3 text-sm"><input type="password" className="block w-full rounded border border-gray-300 bg-white px-3 py-2 dark:border-gray-600 dark:bg-gray-800" placeholder="Current password" value={current} onChange={(e) => setCurrent(e.target.value)} /><input type="password" className="block w-full rounded border border-gray-300 bg-white px-3 py-2 dark:border-gray-600 dark:bg-gray-800" placeholder="New password" value={next} onChange={(e) => setNext(e.target.value)} /><input type="password" className="block w-full rounded border border-gray-300 bg-white px-3 py-2 dark:border-gray-600 dark:bg-gray-800" placeholder="Confirm new password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />{mismatch && <div className="text-red-600">Passwords do not match.</div>}{error && <div className="text-red-600">{error}</div>}{success && <div className="text-green-600">Password changed successfully.</div>}</div><div className="mt-4 flex justify-end gap-2"><button className="rounded border px-3 py-2" onClick={onClose}>Close</button><button className="rounded bg-blue-600 px-3 py-2 text-white disabled:opacity-50" disabled={saving || Boolean(mismatch) || next.length < 8} onClick={() => onSave({ current_password: current, new_password: next })}>Change Password</button></div></div></div>;
}
