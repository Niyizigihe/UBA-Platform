import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { KeyRound, Monitor, RefreshCw, Search } from 'lucide-react';
import { getAuthSessions, getKnownHosts, getKnownUsers } from '../lib/api';
import SeverityBadge from '../components/common/SeverityBadge';
import { SkeletonRows } from '../components/common/Skeleton';
import { formatKigali, formatKigaliRelative } from '../lib/timeUtils';

const logonLabels: Record<number, string> = {
  2: 'Interactive (local console)',
  3: 'Network',
  4: 'Batch',
  5: 'Service',
  7: 'Unlock',
  10: 'Remote Desktop (RDP)',
  11: 'Cached credentials',
};

const failureReasons: Record<string, string> = {
  '0xc0000064': 'Username does not exist',
  '0xc000006a': 'Wrong password',
  '0xc0000234': 'Account locked out',
  '0xc0000072': 'Account disabled',
  '0xc000006f': 'Outside permitted hours',
  '0xc0000070': 'Outside permitted workstation',
  '0xc0000193': 'Account expired',
};

export default function AuthIdentity() {
  const [host, setHost] = useState('');
  const [user, setUser] = useState('');
  const [status, setStatus] = useState('All');
  const [logonType, setLogonType] = useState('All');
  const [hideServiceBatch, setHideServiceBatch] = useState(true);
  const [search, setSearch] = useState('');
  const sessions = useQuery({ queryKey: ['auth-sessions'], queryFn: getAuthSessions, refetchInterval: 30_000 });
  const hosts = useQuery({ queryKey: ['hosts-list'], queryFn: getKnownHosts, refetchInterval: 30_000 });
  const users = useQuery({ queryKey: ['users-list'], queryFn: getKnownUsers, refetchInterval: 30_000 });
  const rows = sessions.data || [];
  const filtered = useMemo(() => rows.filter((r: any) => {
    if (host && r.host !== host) return false;
    if (user && r.username !== user) return false;
    if (hideServiceBatch && [4, 5].includes(Number(r.logon_type))) return false;
    if (status === 'Success' && r.event_id !== 4624) return false;
    if (status === 'Failed' && r.event_id !== 4625) return false;
    if (status === 'Locked' && r.event_id !== 4740) return false;
    if (logonType !== 'All' && Number(r.logon_type) !== Number(logonType)) return false;
    return !search || JSON.stringify(r).toLowerCase().includes(search.toLowerCase());
  }), [rows, host, user, status, logonType, hideServiceBatch, search]);
  const failedByUser = filtered.filter((r: any) => r.event_id === 4625).reduce((acc: Record<string, number>, r: any) => ({ ...acc, [r.username]: (acc[r.username] || 0) + 1 }), {});
  const failedRows = filtered.filter((r: any) => r.event_id === 4625);
  const privileged = filtered.filter((r: any) => r.event_id === 4672);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-gray-100"><KeyRound size={20} /> Auth & Identity</h1>
          <p className="text-sm text-gray-600 dark:text-gray-400">Login events, failures, lockouts, privileged sessions, and identity activity.</p>
        </div>
        <button onClick={() => sessions.refetch()} className="flex items-center gap-2 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"><RefreshCw size={16} /> Refresh</button>
      </div>
      <div className="grid gap-3 md:grid-cols-4">
        <Card label="Successful Logins" value={filtered.filter((r: any) => r.event_id === 4624).length} />
        <Card label="Failed Logins" value={failedRows.length} />
        <Card label="Locked Accounts" value={filtered.filter((r: any) => r.event_id === 4740).length} />
        <Card label="Privileged Sessions" value={privileged.length} />
      </div>
      <div className="flex flex-wrap items-center gap-3 rounded-md border border-gray-200 bg-white p-3 dark:border-gray-700 dark:bg-gray-900">
        <Monitor size={16} className="text-gray-400" />
        <select value={host} onChange={(e) => setHost(e.target.value)} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"><option value="">All Hosts</option>{(hosts.data || []).map((h: any) => <option key={h.hostname} value={h.hostname}>{h.hostname}</option>)}</select>
        <select value={user} onChange={(e) => setUser(e.target.value)} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"><option value="">All Users</option>{(users.data || []).map((u: any) => <option key={`${u.username}-${u.host}`} value={u.username}>{u.username}</option>)}</select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100">{['All', 'Success', 'Failed', 'Locked'].map((v) => <option key={v}>{v}</option>)}</select>
        <select value={logonType} onChange={(e) => setLogonType(e.target.value)} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"><option>All</option>{[2, 3, 7, 10, 11, 4, 5].map((n) => <option key={n} value={n}>{logonLabels[n]}</option>)}</select>
        <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300"><input type="checkbox" checked={hideServiceBatch} onChange={(e) => setHideServiceBatch(e.target.checked)} /> Hide Service/Batch logons</label>
        <div className="relative min-w-[220px] flex-1"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search auth events..." className="w-full rounded-md border border-gray-300 bg-white py-2 pl-8 pr-3 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" /></div>
      </div>
      <Table title={`Login Activity - Showing ${filtered.length} events${hideServiceBatch ? ' (hiding service/batch logons)' : ''}`} loading={sessions.isLoading} headers={['Time', 'Host', 'Username', 'Status', 'Logon Type', 'Source IP', 'Description', 'Severity']} rows={filtered.map((r: any) => [formatKigaliRelative(r.timestamp), r.host, r.username, statusText(r.event_id), logonLabels[Number(r.logon_type)] || '-', r.ip || '-', r.description, <SeverityBadge severity={r.severity} />])} />
      <Table title="Failed Login Tracker" loading={sessions.isLoading} headers={['Time', 'Host', 'Username', 'Source IP', 'Logon Type', 'Failure Reason', 'Status']} rows={failedRows.map((r: any) => [formatKigali(r.timestamp), r.host, r.username, r.ip || '-', logonLabels[Number(r.logon_type)] || '-', failureReasons[String(r.raw?.winlog?.event_data?.SubStatus || '').toLowerCase()] || r.raw?.winlog?.event_data?.FailureReason || 'Unknown', (failedByUser[r.username] || 0) >= 3 ? 'Potential brute force' : 'Normal'])} />
      <Table title="Privileged Sessions" loading={sessions.isLoading} headers={['Time', 'Host', 'Username', 'Privilege Level', 'Description']} rows={privileged.map((r: any) => [formatKigali(r.timestamp), r.host, r.username, 'Administrator privileges', r.description])} />
    </div>
  );
}

function statusText(eventId: number) {
  if (eventId === 4624) return 'Success';
  if (eventId === 4625) return 'Failed';
  if (eventId === 4740) return 'Locked Out';
  if (eventId === 4648) return 'Explicit Credentials';
  if (eventId === 4672) return 'Admin Privileges';
  return 'Session';
}

function Card({ label, value }: { label: string; value: number }) {
  return <div className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900"><div className="text-xs text-gray-600 dark:text-gray-400">{label}</div><div className="mt-2 text-xl font-semibold text-gray-900 dark:text-gray-100">{value.toLocaleString()}</div></div>;
}

function Table({ title, headers, rows, loading }: { title: string; headers: string[]; rows: any[][]; loading: boolean }) {
  return <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900"><h2 className="mb-3 font-medium text-gray-900 dark:text-gray-100">{title}</h2>{loading ? <SkeletonRows /> : <div className="overflow-x-auto"><table data-uba-table className="w-full min-w-[1000px] text-left text-sm"><thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800"><tr>{headers.map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr></thead><tbody>{rows.map((row, i) => <tr key={i} className="border-b border-gray-100 dark:border-gray-800">{row.map((cell, c) => <td key={c} className="px-4 py-2 text-gray-900 dark:text-gray-100">{typeof cell === 'string' || typeof cell === 'number' ? <span className="uba-cell" title={String(cell)}>{String(cell)}</span> : cell}</td>)}</tr>)}</tbody></table></div>}</section>;
}
