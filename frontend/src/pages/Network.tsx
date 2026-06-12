import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Eye, Monitor, RefreshCw, Search, ShieldAlert, X } from 'lucide-react';
import { useMemo, useState } from 'react';
import { getKnownHosts, getNetworkDns, getNetworkExternal } from '../lib/api';
import { SkeletonRows } from '../components/common/Skeleton';
import { formatKigaliShort } from '../lib/timeUtils';

type NetworkRow = Record<string, any>;

export default function Network() {
  const [search, setSearch] = useState('');
  const [selectedHost, setSelectedHost] = useState('');
  const [timeRange, setTimeRange] = useState('24h');
  const [dnsMode, setDnsMode] = useState('likely');
  const [auto, setAuto] = useState(true);
  const [detail, setDetail] = useState<NetworkRow | null>(null);

  const hosts = useQuery({ queryKey: ['hosts-list'], queryFn: getKnownHosts, staleTime: 30_000, refetchInterval: auto ? 30_000 : false });
  const params = { host: selectedHost || undefined, time_range: timeRange };
  const external = useQuery({ queryKey: ['network-external', params], queryFn: () => getNetworkExternal(params), placeholderData: keepPreviousData, refetchInterval: auto ? 30_000 : false });
  const dns = useQuery({ queryKey: ['network-dns', params], queryFn: () => getNetworkDns(params), placeholderData: keepPreviousData, refetchInterval: auto ? 30_000 : false });

  const filteredExternal = useMemo(() => filterByHost(filterRows(external.data || [], search), selectedHost), [external.data, search, selectedHost]);
  const filteredDns = useMemo(() => filterDns(filterByHost(filterRows(dns.data || [], search), selectedHost), dnsMode), [dns.data, search, selectedHost, dnsMode]);
  const suspicious = filteredExternal.filter((row: any) => ![80, 443, 8080, 8443].includes(Number(row.port || row.raw?.destination?.port || 0)));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Network</h1>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> Auto-refresh</label>
          <button className="inline-flex items-center gap-1 rounded border border-gray-300 bg-white px-3 py-1 text-gray-700 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700" onClick={() => { external.refetch(); dns.refetch(); hosts.refetch(); }}>
            <RefreshCw size={14} className={external.isFetching || dns.isFetching ? 'animate-spin' : ''} /> Refresh
          </button>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
          <Monitor size={16} className="text-gray-400" />
          <select className="rounded border border-gray-300 bg-white px-3 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={selectedHost} onChange={(e) => setSelectedHost(e.target.value)}>
            <option value="">All Hosts</option>
            {(hosts.data || []).map((host: any) => <option key={host.hostname} value={host.hostname}>{host.status === 'online' ? 'Online' : 'Offline'} - {host.hostname}</option>)}
          </select>
        </label>
        <select className="rounded border border-gray-300 bg-white px-3 py-2 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={timeRange} onChange={(e) => setTimeRange(e.target.value)}>
          <option value="1h">Last 1 hour</option>
          <option value="6h">Last 6 hours</option>
          <option value="24h">Last 24 hours</option>
          <option value="7d">Last 7 days</option>
          <option value="30d">Last 30 days</option>
        </select>
        <label className="relative block min-w-[260px] flex-1">
          <Search size={16} className="absolute left-2 top-3 text-slate-500" />
          <input className="w-full rounded border border-gray-300 bg-white py-2 pl-8 pr-2 text-gray-900 placeholder-gray-400 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100 dark:placeholder-gray-500" placeholder="Search host, process, IP, domain, URL, page title" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
      </div>
      <section className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard">
        <h2 className="font-medium">Browser Website Visits</h2>
        <p className="text-sm text-slate-500">Browser-origin visits with exact page title and URL when browser history telemetry is available.</p>
        <div className="mt-3 flex flex-wrap gap-2 text-xs">
          {[['likely', 'Likely user-navigated'], ['suspicious', 'Suspicious only'], ['all', 'All sites']].map(([value, label]) => <button key={value} className={`rounded-full px-3 py-1 ${dnsMode === value ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300'}`} onClick={() => setDnsMode(value)}>{label}</button>)}
        </div>
        {dns.isLoading ? <SkeletonRows /> : <NetworkTable rows={filteredDns} columns={['timestamp', 'host', 'username', 'page_title', 'url', 'domain', 'actions']} onView={setDetail} />}
      </section>

      <section className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard">
        <h2 className="font-medium">App Network Activity</h2>
        <p className="text-sm text-slate-500">Outbound network activity from user applications and development tools.</p>
        {external.isLoading ? <SkeletonRows /> : <NetworkTable rows={filteredExternal.filter((row: any) => !String(row.event_type || '').includes('Browser'))} columns={['timestamp', 'host', 'process', 'ip', 'description', 'actions']} onView={setDetail} />}
      </section>

      <section className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard">
        <h2 className="font-medium">External Connections</h2>
        {external.isLoading ? <SkeletonRows /> : <NetworkTable rows={filteredExternal} columns={['timestamp', 'host', 'process', 'ip', 'description', 'actions']} onView={setDetail} />}
      </section>

      <section className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard">
        <h2 className="flex items-center gap-2 font-medium"><ShieldAlert size={16} className="text-orange-500" /> Suspicious Network Activity</h2>
        <p className="text-sm text-slate-500">Connections using unusual ports or traffic patterns that deserve review.</p>
        {external.isLoading ? <SkeletonRows /> : <NetworkTable rows={suspicious} columns={['timestamp', 'host', 'process', 'ip', 'description', 'actions']} onView={setDetail} />}
      </section>

      {detail && (
        <div className="fixed inset-y-0 right-0 z-40 w-full max-w-2xl overflow-auto border-l border-gray-200 bg-white p-4 shadow-2xl dark:border-gray-700 dark:bg-gray-900">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Network Event Details</h2>
            <button className="rounded p-1 hover:bg-gray-100 dark:hover:bg-gray-800" onClick={() => setDetail(null)}><X size={18} /></button>
          </div>
          <div className="grid gap-3 text-sm text-gray-700 dark:text-gray-300">
            <Detail label="Time" value={formatKigaliShort(detail.timestamp)} />
            <Detail label="Host" value={detail.host} />
            <Detail label="User" value={detail.username} />
            <Detail label="Event Type" value={detail.event_type} />
            <Detail label="Page Title" value={detail.page_title} />
            <Detail label="URL" value={detail.url || detail.exact_url} />
            <Detail label="IP / Domain" value={detail.domain || detail.dest_display || detail.ip} />
            <Detail label="Process" value={detail.process} />
            <Detail label="Description" value={detail.description} />
            <Detail label="Explanation" value={detail.explanation} />
          </div>
          <pre className="mt-4 overflow-auto rounded bg-gray-50 p-3 text-xs text-gray-700 dark:bg-gray-800 dark:text-gray-300">{JSON.stringify(detail.raw || detail, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}

function NetworkTable({ rows, columns, onView }: { rows: NetworkRow[]; columns: string[]; onView: (row: NetworkRow) => void }) {
  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-gray-200 dark:border-gray-700">
      <table data-uba-table className="min-w-[1300px] w-full text-left text-sm">
        <thead className="sticky top-0 z-10 bg-gray-100 dark:bg-gray-800">
          <tr>{columns.map((column) => <th className="border-b border-line p-2 text-gray-600 dark:border-darkLine dark:text-gray-400" key={column}>{column === 'domain' ? 'ip / domain' : column}</th>)}</tr>
        </thead>
        <tbody>
          {rows.length === 0 ? <tr><td className="p-4 text-center text-slate-500" colSpan={columns.length}>No network events found</td></tr> : rows.map((row, i) => (
            <tr className="border-b border-line hover:bg-gray-50 dark:border-darkLine dark:hover:bg-gray-800/50" key={`${row.timestamp}-${i}`}>
              {columns.map((column) => (
                <td className="p-2 text-gray-900 dark:text-gray-100" key={column}>
                  {renderCell(row, column, onView)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function renderCell(row: NetworkRow, column: string, onView: (row: NetworkRow) => void) {
  if (column === 'actions') {
    return <button className="rounded border border-gray-300 p-1 dark:border-gray-600" onClick={() => onView(row)}><Eye size={15} /></button>;
  }
  if (column === 'timestamp') {
    return <span className="uba-cell" title={row.timestamp}>{formatKigaliShort(row.timestamp)}</span>;
  }
  if (column === 'page_title') {
    return <span className="uba-truncate" title={String(row.page_title || '-')}>{shortText(String(row.page_title || '-'), 50)}</span>;
  }
  if (column === 'url') {
    return <span className="uba-truncate" title={String(row.url || row.exact_url || '-')}>{shortText(String(row.url || row.exact_url || '-'), 50)}</span>;
  }
  if (column === 'description') {
    return <span className="uba-truncate" title={String(row.description || '-')}>{String(row.description || '-')}</span>;
  }
  if (column === 'domain') {
    const value = row.domain || row.dest_display || row.ip || '-';
    return <span className="uba-cell" title={String(value)}>{String(value)}</span>;
  }
  const value = row[column] ?? '-';
  return <span className="uba-cell" title={String(value)}>{String(value)}</span>;
}

function shortText(value: string, limit = 50) {
  return value.length > limit ? `${value.slice(0, limit)}...` : value;
}

function Detail({ label, value }: { label: string; value?: string | null }) {
  if (!value) return null;
  return <div><div className="text-xs font-semibold uppercase text-gray-500 dark:text-gray-400">{label}</div><div className="mt-1 break-all">{value}</div></div>;
}

function filterRows(rows: any[], query: string) {
  const q = query.trim().toLowerCase();
  if (!q) return rows;
  return rows.filter((row) => JSON.stringify(row).toLowerCase().includes(q));
}

function filterByHost(rows: any[], host: string) {
  if (!host) return rows;
  return rows.filter((row) => String(row.host || '').toLowerCase() === host.toLowerCase());
}

function filterDns(rows: any[], mode: string) {
  if (mode === 'all') return rows;
  const suspiciousTlds = ['.cab', '.xyz', '.tk', '.ml', '.ga', '.cf', '.bit', '.onion', '.i2p', '.dat'];
  const isSuspicious = (row: any) => suspiciousTlds.some((tld) => String(row.description || row.domain || row.url || '').toLowerCase().includes(tld));
  if (mode === 'suspicious') return rows.filter(isSuspicious);
  return rows.filter((row) => !isSuspicious(row));
}
