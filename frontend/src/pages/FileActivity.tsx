import { useMemo, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Eye, FileText, FolderPlus, Monitor, Package, Pencil, Plus, RefreshCw, Search, Trash2 } from 'lucide-react';
import { getFilesRecent, getFileStats, getKnownHosts } from '../lib/api';
import SeverityBadge from '../components/common/SeverityBadge';
import { SkeletonRows } from '../components/common/Skeleton';
import { formatKigali, formatKigaliRelative } from '../lib/timeUtils';

const activityOptions = ['All', 'Created', 'Deleted', 'Permanently Deleted', 'Accessed', 'Modified', 'Installed', 'Folder Created', 'Timestamp Modified'];

function classify(row: any) {
  const path = String(row.path || '');
  const file = String(row.file || '');
  const lower = `${row.description || ''} ${row.activity_type || ''} ${path}`.toLowerCase();
  if (lower.includes('installer') || /\.(exe|msi|bat|cmd)$/i.test(file)) return 'Installed';
  if (lower.includes('folder')) return 'Folder Created';
  if (lower.includes('permanently deleted')) return 'Permanently Deleted';
  if (lower.includes('deleted')) return 'Deleted';
  if (lower.includes('modified') || lower.includes('write')) return 'Modified';
  if (lower.includes('created')) return 'Created';
  return 'Accessed';
}

function ActivityBadge({ activity }: { activity: string }) {
  const map: Record<string, any> = {
    Created: [Plus, 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'],
    'Folder Created': [FolderPlus, 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'],
    Deleted: [Trash2, 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'],
    'Permanently Deleted': [Trash2, 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'],
    Accessed: [Eye, 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400'],
    Modified: [Pencil, 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400'],
    Installed: [Package, 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400'],
  };
  const [Icon, cls] = map[activity] || [FileText, 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-400'];
  return <span className={`inline-flex items-center gap-1 rounded-full px-2 py-1 text-xs font-medium ${cls}`}><Icon size={13} />{activity}</span>;
}

export default function FileActivity() {
  const [host, setHost] = useState('');
  const [search, setSearch] = useState('');
  const [activity, setActivity] = useState('All');
  const [timeRange, setTimeRange] = useState('24h');
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [refreshInterval, setRefreshInterval] = useState(30);
  const files = useQuery({
    queryKey: ['files-recent', { host, timeRange }],
    queryFn: () => getFilesRecent({ host: host || undefined, time_range: timeRange, page_size: 300 }),
    refetchInterval: autoRefresh ? refreshInterval * 1000 : false,
    placeholderData: keepPreviousData,
  });
  const stats = useQuery({
    queryKey: ['files-stats', { host, timeRange }],
    queryFn: () => getFileStats({ host: host || undefined, time_range: timeRange }),
    refetchInterval: autoRefresh ? refreshInterval * 1000 : false,
    placeholderData: keepPreviousData,
  });
  const hosts = useQuery({ queryKey: ['hosts-list'], queryFn: getKnownHosts, refetchInterval: 30_000 });
  const rows = useMemo(() => (files.data || []).map((r: any) => ({ ...r, activity: classify(r) })), [files.data]);
  const filtered = rows.filter((r: any) => {
    const matchesHost = !host || r.host === host;
    const matchesActivity = activity === 'All' || r.activity === activity;
    const matchesSearch = !search || JSON.stringify(r).toLowerCase().includes(search.toLowerCase());
    return matchesHost && matchesActivity && matchesSearch;
  });
  const sensitive = rows.filter((r: any) => /\\windows\\system32\\config\\|ntuser\.dat|password|credential|secret|\.key|private/i.test(String(r.path || ''))).length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-gray-100"><FileText size={20} /> File Activity</h1>
          <p className="text-sm text-gray-600 dark:text-gray-400">File creations, deletions, access, sensitive path activity, and installers.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={() => { files.refetch(); stats.refetch(); }} className="flex items-center gap-2 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"><RefreshCw size={16} className={files.isFetching || stats.isFetching ? 'animate-spin' : ''} /> Refresh</button>
          <label className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400"><input type="checkbox" checked={autoRefresh} onChange={(e) => setAutoRefresh(e.target.checked)} /> Auto</label>
          {autoRefresh && <select value={refreshInterval} onChange={(e) => setRefreshInterval(Number(e.target.value))} className="rounded-md border border-gray-300 bg-white px-2 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"><option value={5}>5s</option><option value={10}>10s</option><option value={30}>30s</option><option value={60}>1m</option></select>}
        </div>
      </div>
      <div className="grid gap-3 md:grid-cols-5">
        <Card label="Files Created" value={stats.data?.files_created ?? rows.filter((r: any) => ['Created', 'Folder Created', 'Installed'].includes(r.activity)).length} onClick={() => setActivity('Created')} />
        <Card label="Files Deleted" value={stats.data?.files_deleted ?? rows.filter((r: any) => r.activity.includes('Deleted')).length} onClick={() => setActivity('Deleted')} />
        <Card label="Files Accessed" value={stats.data?.files_accessed ?? rows.filter((r: any) => r.activity === 'Accessed').length} onClick={() => setActivity('Accessed')} />
        <Card label="Sensitive Access" value={stats.data?.sensitive_access ?? sensitive} />
        <Card label="Bulk Operations" value={stats.data?.bulk_operations ?? 0} />
      </div>
      <div className="flex flex-wrap items-center gap-3 rounded-md border border-gray-200 bg-white p-3 dark:border-gray-700 dark:bg-gray-900">
        <Monitor size={16} className="text-gray-400" />
        <select value={host} onChange={(e) => setHost(e.target.value)} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100">
          <option value="">All Hosts</option>
          {(hosts.data || []).map((h: any) => <option key={h.hostname} value={h.hostname}>{h.status === 'online' ? 'Online' : 'Offline'} - {h.hostname}</option>)}
        </select>
        <select value={timeRange} onChange={(e) => setTimeRange(e.target.value)} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100">
          <option value="15m">Last 15 min</option>
          <option value="1h">Last 1 hour</option>
          <option value="6h">Last 6 hours</option>
          <option value="24h">Last 24 hours</option>
          <option value="7d">Last 7 days</option>
          <option value="30d">Last 30 days</option>
        </select>
        <select value={activity} onChange={(e) => setActivity(e.target.value)} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100">
          {activityOptions.map((opt) => <option key={opt}>{opt}</option>)}
        </select>
        <div className="relative min-w-[220px] flex-1">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search files..." className="w-full rounded-md border border-gray-300 bg-white py-2 pl-8 pr-3 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" />
        </div>
      </div>
      <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
        <div className="mb-3 rounded-md border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800 dark:border-blue-800 dark:bg-blue-950/30 dark:text-blue-300">
          Note: file rename events require Sysmon Event 2 monitoring. File deletion requires Sysmon 8.0+ and FileDelete rules in your Sysmon config.
        </div>
        <h2 className="font-medium text-gray-900 dark:text-gray-100">Recent File Operations</h2>
        {files.isLoading ? <SkeletonRows /> : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[1100px] text-left text-sm">
              <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
                <tr>{['Time', 'Host', 'User', 'Activity', 'File/Path', 'Size', 'Severity', 'Actions'].map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr>
              </thead>
              <tbody>{filtered.map((row: any, i: number) => <tr key={`${row.timestamp}-${i}`} className="border-b border-gray-100 dark:border-gray-800">
                <td className="px-4 py-2 text-gray-900 dark:text-gray-100" title={formatKigali(row.timestamp)}>{formatKigaliRelative(row.timestamp)}</td>
                <td className="px-4 py-2 text-gray-900 dark:text-gray-100">{row.host}</td>
                <td className="px-4 py-2 text-gray-900 dark:text-gray-100">{row.username}</td>
                <td className="px-4 py-2"><ActivityBadge activity={row.activity} /></td>
                <td className="px-4 py-2 text-gray-900 dark:text-gray-100"><span title={row.path}>{row.file || row.path || '-'}</span></td>
                <td className="px-4 py-2 text-gray-600 dark:text-gray-400">-</td>
                <td className="px-4 py-2"><SeverityBadge severity={row.severity} /></td>
                <td className="px-4 py-2 text-gray-600 dark:text-gray-400">{row.event_id}</td>
              </tr>)}</tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function Card({ label, value, onClick }: { label: string; value: number; onClick?: () => void }) {
  return <button type="button" onClick={onClick} className="rounded-md border border-gray-200 bg-white p-4 text-left dark:border-gray-700 dark:bg-gray-900"><div className="text-xs text-gray-600 dark:text-gray-400">{label}</div><div className="mt-2 text-xl font-semibold text-gray-900 dark:text-gray-100">{value.toLocaleString()}</div></button>;
}
