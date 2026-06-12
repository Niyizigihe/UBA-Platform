import { useEffect, useMemo, useState } from 'react';
import type React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Brain, Eye, RefreshCw, RotateCcw, Save, Search, Star } from 'lucide-react';
import { getKnownUsers, getLogs, getMlUserHistory, getUserProfile, getUserProfiles, resetUserScore, saveUserNormalActivities, setUserWatchlist } from '../lib/api';
import { SkeletonRows } from '../components/common/Skeleton';
import { formatKigali } from '../lib/timeUtils';
import TruncatedCell from '../components/common/TruncatedCell';

const riskClasses: Record<string, string> = {
  low: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
  medium: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400',
  high: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
  critical: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'
};

const toList = (value: string) => value.split(',').map((item) => item.trim()).filter(Boolean);
const fromList = (value?: string[]) => (value || []).join(', ');

export default function UserBehavior() {
  const [selectedUser, setSelectedUser] = useState<string | null>(null);
  const [tab, setTab] = useState('Overview');
  const [search, setSearch] = useState('');
  const [draft, setDraft] = useState<any | null>(null);
  const [textDraft, setTextDraft] = useState<Record<string, string>>({});
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ['users-list'], queryFn: getKnownUsers, refetchInterval: 60_000, staleTime: 60_000 });
  const profiles = useQuery({ queryKey: ['user-profiles'], queryFn: getUserProfiles, refetchInterval: 60_000, staleTime: 60_000 });
  const profileMap = useMemo(() => new Map((profiles.data || []).map((profile: any) => [profile.username, profile])), [profiles.data]);
  const rows = useMemo(() => (users.data || []).map((user: any) => ({ ...user, ...(profileMap.get(user.username) || {}) })).filter((user: any) => user?.username && JSON.stringify(user).toLowerCase().includes(search.toLowerCase())), [users.data, profileMap, search]);
  const selected = selectedUser || rows[0]?.username || '';
  const profile = useQuery({ queryKey: ['user-profile', selected], queryFn: () => getUserProfile(selected), enabled: selected.length > 0, staleTime: 30_000 });
  const logs = useQuery({ queryKey: ['user-logs', selected], queryFn: () => getLogs({ username: selected, page_size: 200, time_from: new Date(Date.now() - 86_400_000).toISOString(), show_system_events: true }), enabled: selected.length > 0, staleTime: 30_000 });
  const mlHistory = useQuery({ queryKey: ['ml-history', selected], queryFn: () => getMlUserHistory(selected), enabled: selected.length > 0, staleTime: 60_000 });
  const watch = useMutation({ mutationFn: () => setUserWatchlist(selected, !profile.data?.is_on_watchlist), onSuccess: () => { qc.invalidateQueries({ queryKey: ['user-profile', selected] }); qc.invalidateQueries({ queryKey: ['user-profiles'] }); } });
  const reset = useMutation({ mutationFn: () => resetUserScore(selected), onSuccess: () => { qc.invalidateQueries({ queryKey: ['user-profile', selected] }); qc.invalidateQueries({ queryKey: ['user-profiles'] }); } });
  const saveNormal = useMutation({ mutationFn: (payload: any) => saveUserNormalActivities(selected, payload), onSuccess: () => { qc.invalidateQueries({ queryKey: ['user-profile', selected] }); setDraft(null); } });
  const data = profile.data || {};
  const username = data?.username ?? selected ?? 'Unknown';
  const riskScore = Number(data?.risk_score ?? 0);
  const riskLevel = data?.risk_level ?? 'low';
  const riskReasons = data?.risk_reasons ?? [];
  const loginHistogram = data?.login_hour_histogram ?? {};
  const usualApps = data?.usual_applications ?? [];
  const usualDomains = data?.usual_domains ?? [];
  const eventsToday = Number(data?.events_today ?? data?.event_count_today ?? 0);
  const failedLogins = Number(data?.failed_logins_today ?? 0);
  const usbConnections = Number(data?.usb_connections_today ?? 0);
  const lastActive = data?.last_active ?? null;
  const host = data?.host ?? '';
  const normal = draft || data?.normal_activities || {};
  const loginHours = Object.entries(loginHistogram).map(([hour, count]) => ({ hour, count: Number(count || 0) }));
  const apps = usualApps.slice(0, 10).map((app: any) => ({ name: app?.app_name ?? app?.process ?? 'Unknown app', count: Number(app?.count || 0) }));
  const domains = usualDomains.slice(0, 10);
  const timeline = logs.data?.logs || [];

  useEffect(() => {
    setTextDraft({});
    setDraft(null);
  }, [selected]);

  function updateNormal(key: string, value: unknown) {
    setDraft({ ...normal, [key]: value });
  }

  function updateTextField(key: string, value: string) {
    setTextDraft((current) => ({ ...current, [key]: value }));
    updateNormal(key, toList(value));
  }

  return (
    <div className="grid gap-4 xl:grid-cols-[360px_1fr]">
      <aside className="rounded-md border border-line bg-white p-3 dark:border-darkLine dark:bg-darkCard">
        <div className="flex items-center justify-between gap-2">
          <h1 className="font-semibold">User Behavior</h1>
          <button className="rounded border border-line p-1 dark:border-darkLine" onClick={() => profiles.refetch()}><RefreshCw size={14} /></button>
        </div>
        <label className="relative mt-3 block"><Search size={16} className="absolute left-2 top-3 text-slate-500" /><input className="w-full rounded border border-line bg-white py-2 pl-8 pr-2 text-sm dark:border-darkLine dark:bg-gray-800" placeholder="Search users" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
        {users.isLoading ? <SkeletonRows /> : rows.map((user: any) => (
          <button key={user.username} className={`mt-2 block w-full rounded border border-line p-2 text-left dark:border-darkLine ${selected === user.username ? 'bg-blue-50 dark:bg-blue-900/30' : ''}`} onClick={() => { setSelectedUser(user.username); setDraft(null); }}>
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium">{user.is_on_watchlist ? '* ' : ''}{user.username}</span>
              <span className={`rounded-full px-2 py-0.5 text-xs ${riskClasses[user.risk_level || 'low'] || riskClasses.low}`}>{user.risk_score ?? 0}</span>
            </div>
            <div className="text-xs text-slate-500">{user.host || '-'} | {Number(user.events_today || 0).toLocaleString()} events</div>
          </button>
        ))}
      </aside>
      <section className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard">
        {!selected && <div className="text-slate-500">No users found yet. Check that Winlogbeat is sending username fields.</div>}
        {selected && <>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold">{username}</h2>
              <div className="text-sm text-slate-500">{host || '-'} | Last active: {formatKigali(lastActive)}</div>
            </div>
            {data && <span className={`rounded-full px-3 py-1 text-sm font-semibold ${riskClasses[riskLevel] || riskClasses.low}`}>{riskLevel} {riskScore}/100</span>}
          </div>
          {!profile.data && !profile.isLoading && <div className="mt-3 rounded-md border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800 dark:border-blue-800 dark:bg-blue-950/30 dark:text-blue-300">Behavioral profile is being built. This runs every 5 minutes. Showing available activity data from Elasticsearch below.</div>}
          <div className="mt-3 grid gap-3 md:grid-cols-4">
            <Card label="Risk Score" value={`${riskScore}/100`} />
            <Card label="Events Today" value={eventsToday} />
            <Card label="Failed Logins" value={failedLogins} />
            <Card label="USB Today" value={usbConnections} />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {['Overview', 'Timeline', 'Baseline', 'Normal Activities', 'Risk', 'Alerts'].map((item) => <button key={item} className={`rounded px-3 py-1 text-sm ${tab === item ? 'bg-ink text-white' : 'border border-line dark:border-darkLine'}`} onClick={() => setTab(item)}>{item}</button>)}
            <button className="ml-auto flex items-center gap-1 rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={() => watch.mutate()}><Star size={14} /> {data?.is_on_watchlist ? 'Remove Watchlist' : 'Add Watchlist'}</button>
            <button className="flex items-center gap-1 rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={() => reset.mutate()}><RotateCcw size={14} /> Reset Score</button>
            <button className="flex items-center gap-1 rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={() => { window.location.href = `/logs?search=${encodeURIComponent(selected)}`; }}><Eye size={14} /> View Events</button>
          </div>
          {tab === 'Overview' && <div className="mt-4 grid gap-4 xl:grid-cols-2">
            <Panel title="Risk Reasons"><List items={riskReasons.length ? riskReasons : ['No elevated risk reasons recorded.']} /></Panel>
            <Panel title="Admin Normal Baseline"><List items={[`Apps: ${fromList(normal.applications) || '-'}`, `Domains: ${fromList(normal.domains) || '-'}`, `Hours: ${normal.login_hours?.start ?? 8}:00-${normal.login_hours?.end ?? 18}:00`, `Notes: ${normal.notes || '-'}`]} /></Panel>
          </div>}
          {tab === 'Timeline' && <Panel title="Activity Timeline"><div className="space-y-2 text-sm">{logs.isLoading ? <SkeletonRows /> : timeline.map((event: any) => <div key={`${event.timestamp}-${event.description}`} className="rounded border border-line p-2 dark:border-darkLine"><div className="text-xs text-slate-500">{formatKigali(event.timestamp)} | {event.event_type ?? '-'}</div><div><TruncatedCell value={event.description ?? '-'} maxLen={60} /></div></div>)}</div></Panel>}
          {tab === 'Baseline' && <div className="mt-4 grid gap-4 xl:grid-cols-2">
            <Panel title="Login Hours"><ResponsiveContainer width="100%" height={220}><BarChart data={loginHours}><XAxis dataKey="hour" /><YAxis /><Tooltip /><Bar dataKey="count" fill="#2563eb" /></BarChart></ResponsiveContainer></Panel>
            <Panel title="Usual Applications"><ResponsiveContainer width="100%" height={220}><BarChart data={apps} layout="vertical"><XAxis type="number" /><YAxis type="category" dataKey="name" width={120} /><Tooltip /><Bar dataKey="count" fill="#16a34a" /></BarChart></ResponsiveContainer></Panel>
            <Panel title="Usual Domains"><List items={domains.map((domain: any) => `${domain?.domain ?? 'Unknown domain'}: ${domain?.count ?? 0}`)} /></Panel>
          </div>}
          {tab === 'Normal Activities' && <Panel title="Admin-defined Normal Activities">
            <div className="grid gap-3 md:grid-cols-2">
              <TextList label="Normal applications" value={textDraft.applications ?? fromList(normal.applications)} onChange={(v) => updateTextField('applications', v)} />
              <TextList label="Normal websites/domains" value={textDraft.domains ?? fromList(normal.domains)} onChange={(v) => updateTextField('domains', v)} />
              <TextList label="Normal file paths" value={textDraft.file_paths ?? fromList(normal.file_paths)} onChange={(v) => updateTextField('file_paths', v)} />
              <TextList label="Normal network destinations" value={textDraft.network_destinations ?? fromList(normal.network_destinations)} onChange={(v) => updateTextField('network_destinations', v)} />
              <label className="text-sm">Work start hour<input type="number" min={0} max={23} className="mt-1 block w-full rounded border border-line px-3 py-2 dark:border-darkLine dark:bg-gray-800" value={normal.login_hours?.start ?? 8} onChange={(e) => updateNormal('login_hours', { ...(normal.login_hours || {}), start: Number(e.target.value) })} /></label>
              <label className="text-sm">Work end hour<input type="number" min={0} max={23} className="mt-1 block w-full rounded border border-line px-3 py-2 dark:border-darkLine dark:bg-gray-800" value={normal.login_hours?.end ?? 18} onChange={(e) => updateNormal('login_hours', { ...(normal.login_hours || {}), end: Number(e.target.value) })} /></label>
              <label className="text-sm md:col-span-2">Notes<textarea className="mt-1 block w-full rounded border border-line px-3 py-2 dark:border-darkLine dark:bg-gray-800" rows={3} value={normal.notes || ''} onChange={(e) => updateNormal('notes', e.target.value)} /></label>
            </div>
            <button className="mt-3 flex items-center gap-1 rounded bg-ink px-3 py-2 text-sm text-white" onClick={() => saveNormal.mutate(normal)}><Save size={14} /> Save normal activities</button>
          </Panel>}
          {tab === 'Risk' && <Panel title="Risk Breakdown"><List items={riskReasons.length ? riskReasons : ['No risk reasons recorded.']} /><div className="mt-4 rounded-md border border-purple-200 bg-purple-50 p-3 dark:border-purple-800 dark:bg-purple-950/30">{data?.ml_enabled ? <><div className="flex items-center gap-2 font-medium text-purple-700 dark:text-purple-300"><Brain size={16} /> ML Score {Number(data?.ml_score || 0).toFixed(1)}% - {data?.ml_status || 'NORMAL'}</div>{(mlHistory.data?.history || []).length > 1 && <div className="mt-3 h-44"><ResponsiveContainer width="100%" height="100%"><BarChart data={(mlHistory.data?.history || []).map((row: any, index: number) => ({ name: `${index + 1}`, score: row.ml_score }))}><XAxis dataKey="name" /><YAxis /><Tooltip /><Bar dataKey="score" fill="#7c3aed" /></BarChart></ResponsiveContainer></div>}</> : <div className="text-sm text-purple-700 dark:text-purple-300">Enable in Settings to run ML scoring for this user.</div>}</div><div className="mt-3 font-medium">Total: {riskScore}/100</div></Panel>}
          {tab === 'Risk' && <Panel title="Risk Breakdown"><List items={riskReasons.length ? riskReasons : ['No risk reasons recorded.']} /><div className="mt-4 rounded-md border border-purple-200 bg-purple-50 p-3 dark:border-purple-800 dark:bg-purple-950/30">{data?.ml_enabled ? <><div className="flex items-center gap-2 font-medium text-purple-700 dark:text-purple-300"><Brain size={16} /> ML Score {Number(data?.ml_score || 0).toFixed(1)}% - {data?.ml_status || 'NORMAL'}</div><div className="mt-3 text-sm text-purple-800 dark:text-purple-300"><div className="mb-1 font-medium">Why the model scored this user this way</div><List items={(data?.ml_explanations || []).length ? data.ml_explanations : ['No ML explanation available yet.']} /></div>{(mlHistory.data?.history || []).length > 1 && <div className="mt-3 h-44"><ResponsiveContainer width="100%" height="100%"><BarChart data={(mlHistory.data?.history || []).map((row: any, index: number) => ({ name: `${index + 1}`, score: row.ml_score }))}><XAxis dataKey="name" /><YAxis /><Tooltip /><Bar dataKey="score" fill="#7c3aed" /></BarChart></ResponsiveContainer></div>}</> : <div className="text-sm text-purple-700 dark:text-purple-300">Enable in Settings to run ML scoring for this user.</div>}</div><div className="mt-3 font-medium">Total: {riskScore}/100</div></Panel>}
          {tab === 'Alerts' && <Panel title="Alert History"><div className="overflow-x-auto"><table className="min-w-[800px] w-full text-left text-sm"><thead><tr>{['Severity', 'Rule', 'Status', 'Triggered', 'Description'].map((h) => <th key={h} className="border-b border-line p-2 dark:border-darkLine">{h}</th>)}</tr></thead><tbody>{(data?.alerts || []).map((alert: any) => <tr key={alert.alert_id || alert.id} className="border-b border-line dark:border-darkLine"><td className="p-2">{alert.severity ?? '-'}</td><td className="p-2">{alert.rule_name ?? '-'}</td><td className="p-2">{alert.status ?? '-'}</td><td className="p-2">{formatKigali(alert.triggered_at)}</td><td className="p-2"><TruncatedCell value={alert.description ?? '-'} maxLen={60} /></td></tr>)}</tbody></table></div></Panel>}
        </>}
      </section>
    </div>
  );
}

function Card({ label, value }: { label: string; value: string | number }) {
  return <div className="rounded-md border border-line p-3 dark:border-darkLine"><div className="text-xs text-slate-500">{label}</div><div className="mt-2 font-semibold">{typeof value === 'number' ? value.toLocaleString() : value}</div></div>;
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return <div className="mt-4 rounded-md border border-line p-3 dark:border-darkLine"><h3 className="mb-3 font-medium">{title}</h3>{children}</div>;
}

function List({ items }: { items: string[] }) {
  return <ul className="space-y-2 text-sm">{items.map((item) => <li key={item}>{item}</li>)}</ul>;
}

function TextList({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return <label className="text-sm">{label}<textarea className="mt-1 block w-full rounded border border-line px-3 py-2 dark:border-darkLine dark:bg-gray-800" rows={3} value={value} onChange={(e) => onChange(e.target.value)} placeholder="Comma separated" /></label>;
}
