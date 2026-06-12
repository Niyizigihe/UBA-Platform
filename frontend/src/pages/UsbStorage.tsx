import { useMemo, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { HardDrive, Monitor, RefreshCw, Search, ShieldAlert } from 'lucide-react';
import SeverityBadge from '../components/common/SeverityBadge';
import { getKnownHosts, getUsbDevices, getUsbEvents, getUsbSetupStatus, getUsbTransfers } from '../lib/api';
import { formatKigali } from '../lib/timeUtils';

export default function UsbStorage() {
  const [host, setHost] = useState('');
  const [search, setSearch] = useState('');
  const [timeRange, setTimeRange] = useState('24h');
  const hosts = useQuery({ queryKey: ['hosts-list'], queryFn: getKnownHosts, refetchInterval: 30_000 });
  const events = useQuery({ queryKey: ['usb-events', host, timeRange], queryFn: () => getUsbEvents({ host: host || undefined, time_range: timeRange }), refetchInterval: 30_000, placeholderData: keepPreviousData, staleTime: 10_000 });
  const transfers = useQuery({ queryKey: ['usb-transfers', host, timeRange], queryFn: () => getUsbTransfers({ host: host || undefined, time_range: timeRange }), refetchInterval: 30_000, placeholderData: keepPreviousData, staleTime: 10_000 });
  const devices = useQuery({ queryKey: ['usb-devices'], queryFn: getUsbDevices, refetchInterval: 30_000, placeholderData: keepPreviousData, staleTime: 10_000 });
  const setup = useQuery({ queryKey: ['usb-setup-status'], queryFn: getUsbSetupStatus, refetchInterval: 60_000 });
  const rows = events.data || [];
  const deviceRows = devices.data || [];
  const transferRows = transfers.data || [];
  const q = search.toLowerCase();
  const filtered = useMemo(() => rows.filter((r: any) => !q || JSON.stringify(r).toLowerCase().includes(q)), [rows, q]);
  const potentialExfil = transferRows.filter((r: any) => r.severity === 'high').length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-gray-100"><HardDrive size={20} /> USB & Storage</h1>
          <p className="text-sm text-gray-600 dark:text-gray-400">USB device connections, removable storage history, and possible file transfers.</p>
        </div>
        <button className="flex items-center gap-2 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" onClick={() => { events.refetch(); transfers.refetch(); devices.refetch(); }}>
          <RefreshCw size={16} /> Refresh
        </button>
      </div>

      <div className="grid gap-3 md:grid-cols-4">
        <Card label={`USB Connections (${timeRange})`} value={rows.length} />
        <Card label="Files Transferred" value={transferRows.reduce((sum: number, r: any) => sum + Number(r.files_transferred || 0), 0)} />
        <Card label="Unique Devices" value={deviceRows.length} />
        <Card label="Potential Exfiltrations" value={potentialExfil} danger={potentialExfil > 0} />
      </div>

      {setup.data && setup.data.event_6416_count === 0 && (
        <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-300">
          <div className="font-medium">USB audit setup needs attention</div>
          <div className="mt-1">{setup.data.message}</div>
          <div className="mt-2">Run as Administrator: auditpol /set /subcategory:"Removable Storage" /success:enable /failure:enable, then restart Winlogbeat and reconnect a USB device.</div>
        </div>
      )}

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
        <div className="relative min-w-[220px] flex-1">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search USB events..." className="w-full rounded-md border border-gray-300 bg-white py-2 pl-8 pr-3 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" />
        </div>
      </div>

      <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
        <h2 className="mb-3 font-medium text-gray-900 dark:text-gray-100">USB Connections</h2>
        {filtered.length === 0 && (
          <div className="mb-3 rounded-md border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800 dark:border-blue-800 dark:bg-blue-950/30 dark:text-blue-300">
            No USB events detected. Enable removable storage auditing on each monitored PC with: auditpol /set /subcategory:"Removable Storage" /success:enable /failure:enable, then restart Winlogbeat and connect a USB device.
          </div>
        )}
        <div className="overflow-x-auto">
          <table data-uba-table className="w-full min-w-[1100px] text-left text-sm">
            <colgroup>
              <col style={{ width: '170px' }} />
              <col style={{ width: '140px' }} />
              <col style={{ width: '140px' }} />
              <col style={{ width: '220px' }} />
              <col style={{ width: '120px' }} />
              <col style={{ width: '130px' }} />
              <col style={{ width: '260px' }} />
              <col style={{ width: '110px' }} />
            </colgroup>
            <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
              <tr>{['Time', 'Host', 'User', 'Device Name', 'Device Type', 'Class', 'Instance ID', 'Severity'].map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr>
            </thead>
            <tbody>
              {filtered.map((row: any, i: number) => (
                <tr key={`${row.timestamp}-${i}`} className="border-b border-gray-100 dark:border-gray-800">
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100" title={formatKigali(row.timestamp)}>{formatKigali(row.timestamp)}</td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100"><span className="uba-cell" title={row.host}>{row.host}</span></td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100"><span className="uba-cell" title={row.username}>{row.username}</span></td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100"><span className="uba-cell" title={row.device_name || '-'}>{row.device_name || '-'}</span></td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100"><span className="uba-cell" title={row.device_type || '-'}>{row.device_type || '-'}</span></td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100"><span className="uba-cell" title={row.device_class || '-'}>{row.device_class || '-'}</span></td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100"><span className="uba-cell" title={row.device_instance_id || '-'}>{row.device_instance_id || '-'}</span></td>
                  <td className="px-4 py-2"><SeverityBadge severity={row.severity || 'medium'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <Table title="File Transfer Analysis" headers={['Time', 'Host', 'User', 'Device', 'Files', 'Severity', 'Description']} rows={transferRows.map((r: any) => [formatKigali(r.timestamp), r.host, r.username, r.device_name || '-', r.files_transferred || 0, <SeverityBadge severity={r.severity || 'medium'} />, r.description])} />
      <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
        <h2 className="mb-3 font-medium text-gray-900 dark:text-gray-100">Device History</h2>
        <div className="overflow-x-auto">
          <table data-uba-table className="w-full min-w-[900px] text-left text-sm">
            <colgroup>
              <col style={{ width: '180px' }} />
              <col style={{ width: '160px' }} />
              <col style={{ width: '160px' }} />
              <col style={{ width: '80px' }} />
              <col style={{ width: '180px' }} />
              <col style={{ width: '160px' }} />
            </colgroup>
            <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
              <tr>{['Device Name', 'First Seen', 'Last Seen', 'Connections', 'Hosts', 'Users'].map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr>
            </thead>
            <tbody>
              {deviceRows.map((d: any, i: number) => (
                <tr key={i} className="border-b border-gray-100 dark:border-gray-800">
                  <td className="px-4 py-2">
                    <span className="font-medium text-gray-900 dark:text-gray-100">{d.device_name || 'Unknown Device'}</span>
                    {d.device_instance_id && <div className="text-xs text-gray-400 truncate max-w-[160px]" title={d.device_instance_id}>{d.device_instance_id}</div>}
                  </td>
                  <td className="px-4 py-2 text-gray-700 dark:text-gray-300">{formatKigali(d.first_seen)}</td>
                  <td className="px-4 py-2 text-gray-700 dark:text-gray-300">{formatKigali(d.last_seen)}</td>
                  <td className="px-4 py-2 text-center font-semibold text-gray-900 dark:text-gray-100">{d.times_connected || 0}</td>
                  <td className="px-4 py-2 text-gray-700 dark:text-gray-300">{(d.hosts || []).filter(Boolean).join(', ') || '-'}</td>
                  <td className="px-4 py-2 text-gray-700 dark:text-gray-300">{(d.users || []).filter(Boolean).join(', ') || '-'}</td>
                </tr>
              ))}
              {deviceRows.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-sm text-gray-500">No device history recorded yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function Card({ label, value, danger }: { label: string; value: number; danger?: boolean }) {
  return <div className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900"><div className="flex items-center gap-2 text-xs text-gray-600 dark:text-gray-400">{danger && <ShieldAlert size={14} className="text-red-500" />}{label}</div><div className={`mt-2 text-2xl font-semibold ${danger ? 'text-red-600 dark:text-red-400' : 'text-gray-900 dark:text-gray-100'}`}>{Number(value || 0).toLocaleString()}</div></div>;
}

function Table({ title, headers, rows }: { title: string; headers: string[]; rows: any[][] }) {
  return (
    <section className="rounded-md border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
      <h2 className="mb-3 font-medium text-gray-900 dark:text-gray-100">{title}</h2>
      <div className="overflow-x-auto">
        <table data-uba-table className="w-full min-w-[1000px] text-left text-sm">
          <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
            <tr>{headers.map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr>
          </thead>
          <tbody>{rows.map((row, i) => <tr key={i} className="border-b border-gray-100 dark:border-gray-800">{row.map((cell, c) => <td key={c} className="px-4 py-2 text-gray-900 dark:text-gray-100">{typeof cell === 'string' || typeof cell === 'number' ? <span className="uba-cell" title={String(cell)}>{String(cell)}</span> : cell}</td>)}</tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}
