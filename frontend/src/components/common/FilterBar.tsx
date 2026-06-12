import { Circle, Download, FilterX, Search } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { getKnownHosts, getKnownUsers } from '../../lib/api';

interface Props {
  filters: Record<string, string>;
  onChange: (filters: Record<string, string>) => void;
  onExport?: () => void;
}

const eventTypes = ['Authentication', 'Process Launch', 'Process Exit', 'File Created', 'File Deleted', 'File Accessed', 'Registry Change', 'Network Connection', 'Website Visit', 'USB Device', 'PowerShell', 'Scheduled Task', 'Service', 'System', 'Defender Alert', 'DNS Background'];
const eventIds = ['4624', '4625', '4634', '4647', '4648', '4672', '4740', '4768', '4769', '4776', '4720', '4722', '4723', '4724', '4725', '4726', '4728', '4732', '4660', '4663', '4657', '4670', '4688', '4689', '5140', '5145', '5156', '6416', '6005', '6006', '6008', '1074', '7034', '7036', '7045', '1', '2', '3', '5', '11', '12', '13', '15', '22', '23', '4103', '4104'];

export default function FilterBar({ filters, onChange, onExport }: Props) {
  const hosts = useQuery({ queryKey: ['hosts-list'], queryFn: getKnownHosts, staleTime: 30_000, refetchInterval: 30_000 });
  const users = useQuery({ queryKey: ['users-list'], queryFn: getKnownUsers, staleTime: 30_000, refetchInterval: 30_000 });
  const set = (key: string, value: string) => {
    const next = { ...filters, [key]: value };
    if (!value) delete next[key];
    onChange(next);
  };
  const clearKey = (key: string) => {
    const next = { ...filters };
    delete next[key];
    onChange(next);
  };
  const hostRows = [...(hosts.data || [])].sort((a: any, b: any) => (a.status === b.status ? a.hostname.localeCompare(b.hostname) : a.status === 'online' ? -1 : 1));
  const userRows = (users.data || []).filter((user: any) => !filters.host || user.host?.toLowerCase() === filters.host.toLowerCase());
  const chips = Object.entries(filters).filter(([, value]) => value);
  return (
    <div className="rounded-md border border-line bg-white p-3 dark:border-darkLine dark:bg-darkCard">
      <div className="grid gap-2 md:grid-cols-3 xl:grid-cols-6">
        <select className="rounded border border-gray-300 bg-white px-2 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={filters.timeRange ?? '24h'} onChange={(e) => set('timeRange', e.target.value)}>
          <option value="15m">Last 15 min</option><option value="1h">Last 1 hour</option><option value="6h">Last 6 hours</option><option value="24h">Last 24 hours</option><option value="7d">Last 7 days</option><option value="30d">Last 30 days</option>
        </select>
        <select className="rounded border border-gray-300 bg-white px-2 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={filters.host ?? ''} onChange={(e) => set('host', e.target.value)}>
          <option value="">All hosts</option>
          {hostRows.map((host: any) => <option key={host.hostname} value={host.hostname}>{host.status === 'online' ? 'Online' : 'Offline'} - {host.hostname} ({Number(host.event_count_today || 0).toLocaleString()} events)</option>)}
        </select>
        <select className="rounded border border-gray-300 bg-white px-2 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={filters.username ?? ''} onChange={(e) => set('username', e.target.value)}>
          <option value="">All users</option>
          {userRows.map((user: any) => <option key={`${user.username}-${user.host}`} value={user.username}>{user.username} ({user.host || '-'}: {Number(user.event_count_today || 0).toLocaleString()})</option>)}
        </select>
        <select className="rounded border border-gray-300 bg-white px-2 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={filters.event_type ?? ''} onChange={(e) => set('event_type', e.target.value)}>
          <option value="">All event types</option>{eventTypes.map((x) => <option key={x}>{x}</option>)}
        </select>
        <select className="rounded border border-gray-300 bg-white px-2 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={filters.severity ?? ''} onChange={(e) => set('severity', e.target.value)}>
          <option value="">All severities</option>{['critical', 'high', 'medium', 'low', 'info'].map((x) => <option key={x}>{x}</option>)}
        </select>
        <select className="rounded border border-gray-300 bg-white px-2 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={filters.event_id ?? ''} onChange={(e) => set('event_id', e.target.value)}>
          <option value="">All event IDs</option>{eventIds.map((x) => <option key={x}>{x}</option>)}
        </select>
      </div>
      <div className="mt-2 grid gap-2 md:grid-cols-[160px_1fr_auto]">
        <input type="number" min={1} max={10000} className="rounded border border-gray-300 bg-white px-2 py-2 text-gray-900 placeholder-gray-400 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100 dark:placeholder-gray-500" placeholder="Last N events" value={filters.last_n ?? ''} onChange={(e) => set('last_n', e.target.value)} />
        <label className="relative block"><Search size={16} className="absolute left-2 top-3 text-slate-500" /><input className="w-full rounded border border-gray-300 bg-white py-2 pl-8 pr-2 text-gray-900 placeholder-gray-400 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100 dark:placeholder-gray-500" placeholder="Search description, command, IP, file path" value={filters.search ?? ''} onChange={(e) => set('search', e.target.value)} /></label>
        <div className="flex flex-wrap gap-2">
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={filters.show_system_events === 'true'} onChange={(e) => set('show_system_events', String(e.target.checked))} /> Show system</label>
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={filters.show_background_processes === 'true'} onChange={(e) => set('show_background_processes', String(e.target.checked))} /> Background</label>
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={filters.show_loopback_network === 'true'} onChange={(e) => set('show_loopback_network', String(e.target.checked))} /> Loopback</label>
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={filters.hide_local_website_visits !== 'false'} onChange={(e) => set('hide_local_website_visits', String(e.target.checked))} /> Hide localhost visits</label>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {chips.map(([key, value]) => <button key={key} className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2 py-1 text-xs text-gray-700 dark:bg-gray-800 dark:text-gray-300" onClick={() => clearKey(key)}><Circle size={8} /> {key}: {value}</button>)}
        <button className="inline-flex items-center gap-1 rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={() => onChange({})}><FilterX size={14} /> Clear All</button>
        <button className="inline-flex items-center gap-1 rounded bg-ink px-3 py-1 text-sm text-white" onClick={onExport}><Download size={14} /> Export CSV</button>
      </div>
    </div>
  );
}
