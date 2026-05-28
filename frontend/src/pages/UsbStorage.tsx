import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { HardDrive, Monitor, RefreshCw, Search, ShieldAlert } from 'lucide-react';
import SeverityBadge from '../components/common/SeverityBadge';
import { getKnownHosts, getUsbDevices, getUsbEvents, getUsbSetupStatus, getUsbTransfers } from '../lib/api';
import { formatKigali, formatKigaliRelative } from '../lib/timeUtils';

export default function UsbStorage() {
  const [host, setHost] = useState('');
  const [search, setSearch] = useState('');
  const hosts = useQuery({ queryKey: ['hosts-list'], queryFn: getKnownHosts, refetchInterval: 30_000 });
  const events = useQuery({ queryKey: ['usb-events', host], queryFn: () => getUsbEvents({ host: host || undefined }), refetchInterval: 30_000 });
  const transfers = useQuery({ queryKey: ['usb-transfers', host], queryFn: () => getUsbTransfers({ host: host || undefined }), refetchInterval: 30_000 });
  const devices = useQuery({ queryKey: ['usb-devices'], queryFn: getUsbDevices, refetchInterval: 30_000 });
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
        <Card label="USB Connections Today" value={rows.length} />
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
          <table className="w-full min-w-[1100px] text-left text-sm">
            <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
              <tr>{['Time', 'Host', 'User', 'Device Name', 'Device Type', 'Class', 'Instance ID', 'Severity'].map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr>
            </thead>
            <tbody>
              {filtered.map((row: any, i: number) => (
                <tr key={`${row.timestamp}-${i}`} className="border-b border-gray-100 dark:border-gray-800">
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100" title={formatKigali(row.timestamp)}>{formatKigaliRelative(row.timestamp)}</td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100">{row.host}</td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100">{row.username}</td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100">{row.device_name || '-'}</td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100">{row.device_type || '-'}</td>
                  <td className="px-4 py-2 text-gray-900 dark:text-gray-100">{row.device_class || '-'}</td>
                  <td className="max-w-[280px] truncate px-4 py-2 text-gray-900 dark:text-gray-100" title={row.device_instance_id}>{row.device_instance_id || '-'}</td>
                  <td className="px-4 py-2"><SeverityBadge severity={row.severity || 'medium'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <Table title="File Transfer Analysis" headers={['Time', 'Host', 'User', 'Device', 'Files', 'Severity', 'Description']} rows={transferRows.map((r: any) => [formatKigali(r.timestamp), r.host, r.username, r.device_name || '-', r.files_transferred || 0, <SeverityBadge severity={r.severity || 'medium'} />, r.description])} />
      <Table title="Device History" headers={['Device ID', 'Device Name', 'First Seen', 'Last Seen', 'Times Connected', 'Hosts Used On', 'Users']} rows={deviceRows.map((d: any) => [d.device_instance_id, d.device_name || '-', formatKigali(d.first_seen), formatKigali(d.last_seen), d.times_connected || 0, (d.hosts || []).join(', '), (d.users || []).join(', ')])} />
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
        <table className="w-full min-w-[1000px] text-left text-sm">
          <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
            <tr>{headers.map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}</tr>
          </thead>
          <tbody>{rows.map((row, i) => <tr key={i} className="border-b border-gray-100 dark:border-gray-800">{row.map((cell, c) => <td key={c} className="px-4 py-2 text-gray-900 dark:text-gray-100">{cell}</td>)}</tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}
