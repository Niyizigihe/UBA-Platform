import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Activity, Cpu, Info as InfoIcon, Monitor, RefreshCw, Search } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { getHosts, getSystemBootHistory, getSystemHostStats } from '../lib/api';
import { formatKigali, formatKigaliRelative } from '../lib/timeUtils';

export default function SystemUsage() {
  const [host, setHost] = useState('');
  const [search, setSearch] = useState('');
  const hostsQuery = useQuery({ queryKey: ['hosts'], queryFn: getHosts, refetchInterval: 30_000 });
  const stats = useQuery({ queryKey: ['system-host-stats', host], queryFn: () => getSystemHostStats(host), refetchInterval: 30_000 });
  const boot = useQuery({ queryKey: ['system-boot-history', host], queryFn: () => getSystemBootHistory(host), refetchInterval: 30_000 });
  const hosts = hostsQuery.data || [];
  const selected = hosts.find((h: any) => h.hostname === host) || hosts[0];
  const filteredHosts = useMemo(() => {
    const q = search.toLowerCase();
    return hosts.filter((h: any) => !q || JSON.stringify(h).toLowerCase().includes(q));
  }, [hosts, search]);
  const online = hosts.filter((h: any) => h.status === 'online').length;
  const totalEvents = hosts.reduce((sum: number, h: any) => sum + Number(h.total_events_today || 0), 0);
  const hourlyRows = stats.data?.events_per_hour || stats.data?.per_hour || [];
  const eventTypeRows = Object.entries(stats.data?.events_by_type || {}).map(([type, count]) => [type, Number(count || 0).toLocaleString()]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-gray-100"><Cpu size={20} /> System Usage</h1>
          <p className="text-sm text-gray-600 dark:text-gray-400">Host health, system identity, boot history, and event volume.</p>
        </div>
        <button className="flex items-center gap-2 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" onClick={() => { hostsQuery.refetch(); stats.refetch(); boot.refetch(); }}>
          <RefreshCw size={16} /> Refresh
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-md border border-gray-200 bg-white p-3 dark:border-gray-700 dark:bg-gray-900">
        <Monitor size={16} className="text-gray-400" />
        <select value={host} onChange={(e) => setHost(e.target.value)} className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100">
          <option value="">All Hosts</option>
          {hosts.map((h: any) => <option key={h.hostname} value={h.hostname}>{h.status === 'online' ? 'Online' : 'Offline'} - {h.hostname}</option>)}
        </select>
        <div className="relative min-w-[220px] flex-1">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search hosts..." className="w-full rounded-md border border-gray-300 bg-white py-2 pl-8 pr-3 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" />
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-4">
        <Card label="Total Hosts" value={hosts.length} />
        <Card label="Online" value={online} />
        <Card label="Offline" value={hosts.length - online} />
        <Card label="Avg Events/Hour" value={Math.round(Number(stats.data?.avg_events_per_hour || totalEvents / 24))} />
      </div>

      <section className="rounded-md border border-amber-200 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/30">
        <div className="flex items-center gap-2 text-amber-700 dark:text-amber-400">
          <InfoIcon size={16} />
          <span className="font-medium">System Metrics Not Available</span>
        </div>
        <p className="mt-1 text-sm text-amber-600 dark:text-amber-300">
          CPU usage, RAM usage, and disk metrics require Metricbeat. This platform is currently using Winlogbeat event data, so System Usage shows OS identity, uptime and event activity from logs.
        </p>
      </section>

      {selected && (
        <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
          <h2 className="mb-3 flex items-center gap-2 font-medium text-gray-900 dark:text-gray-100"><Monitor size={18} /> {selected.hostname}</h2>
          <div className="grid gap-3 text-sm md:grid-cols-2 lg:grid-cols-3">
            <Info label="Status" value={`${selected.status?.toUpperCase()} - last seen ${formatKigaliRelative(selected.last_seen)}`} />
            <Info label="OS" value={`${selected.os_name || selected.os_info || '-'} (Build ${selected.os_build || '-'})`} />
            <Info label="Kernel" value={selected.os_kernel || '-'} />
            <Info label="Architecture" value={selected.architecture || '-'} />
            <Info label="Primary IP" value={selected.primary_ip || selected.ip_address || '-'} />
            <Info label="Primary MAC" value={selected.primary_mac || '-'} />
            <Info label="Agent" value={`Winlogbeat ${selected.agent_version || '-'} (${selected.agent_id || '-'})`} />
            <Info label="Host ID" value={selected.host_id || '-'} />
            <Info label="First Seen" value={formatKigali(selected.first_seen)} />
            <Info label="Events Last Hour" value={Number(stats.data?.events_last_hour || 0).toLocaleString()} />
            <Info label="Events This Week" value={Number(stats.data?.events_this_week || 0).toLocaleString()} />
          </div>
        </section>
      )}

      <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
        <h2 className="mb-3 flex items-center gap-2 font-medium text-gray-900 dark:text-gray-100"><Activity size={18} /> Event Rate</h2>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={hourlyRows}>
              <CartesianGrid stroke="#33415533" />
              <XAxis dataKey="time" tick={{ fill: '#64748b', fontSize: 11 }} />
              <YAxis tick={{ fill: '#64748b', fontSize: 11 }} />
              <Tooltip />
              <Area dataKey="count" stroke="#2563eb" fill="#2563eb33" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>

      <Table title="Events by Type" headers={['Event Type', 'Count This Week']} rows={eventTypeRows} />
      <Table title="Top Users" headers={['Username', 'Events']} rows={(stats.data?.top_users || []).map((r: any) => [r.username, r.count])} />
      <Table title="Top Processes" headers={['Application', 'Events']} rows={(stats.data?.top_processes || []).map((r: any) => [r.app, r.count])} />
      <Table title="Event Count" headers={['Event ID', 'Count This Week']} rows={(stats.data?.event_counts || []).map((r: any) => [r.event_id, r.count_this_week])} />
      <Table title="Boot / Shutdown History" headers={['Time', 'Host', 'Event', 'Initiated By', 'Reason', 'Duration']} rows={(boot.data?.items || []).map((r: any) => [formatKigali(r.time), r.host, r.event, r.initiated_by || '-', r.reason || '-', r.duration_seconds ? `${Math.round(r.duration_seconds / 60)} min` : '-'])} />
      {!host && <Table title="All Hosts Comparison" headers={['Status', 'Hostname', 'OS', 'IP', 'Events Today', 'Last Seen', 'Agent']} rows={filteredHosts.map((h: any) => [h.status, h.hostname, h.os_name || h.os_info || '-', h.primary_ip || h.ip_address || '-', h.total_events_today || 0, formatKigaliRelative(h.last_seen), h.agent_version || '-'])} />}
    </div>
  );
}

function Card({ label, value }: { label: string; value: number }) {
  return <div className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900"><div className="text-xs text-gray-600 dark:text-gray-400">{label}</div><div className="mt-2 text-2xl font-semibold text-gray-900 dark:text-gray-100">{Number(value || 0).toLocaleString()}</div></div>;
}

function Info({ label, value }: { label: string; value: string }) {
  return <div><div className="text-xs text-gray-500 dark:text-gray-400">{label}</div><div className="break-all text-gray-900 dark:text-gray-100">{value}</div></div>;
}

function Table({ title, headers, rows }: { title: string; headers: string[]; rows: any[][] }) {
  return (
    <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
      <h2 className="mb-3 font-medium text-gray-900 dark:text-gray-100">{title}</h2>
      <div className="overflow-x-auto">
        <table data-uba-table className="w-full min-w-[800px] text-left text-sm">
          <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
            <tr>{headers.map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr>
          </thead>
          <tbody>{rows.map((row, i) => <tr key={i} className="border-b border-gray-100 dark:border-gray-800">{row.map((cell, c) => <td key={c} className="px-4 py-2 text-gray-900 dark:text-gray-100">{typeof cell === 'string' || typeof cell === 'number' ? <span className="uba-cell" title={String(cell)}>{String(cell)}</span> : cell}</td>)}</tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}
