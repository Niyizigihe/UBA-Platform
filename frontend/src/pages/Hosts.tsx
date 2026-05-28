import LiveIndicator from '../components/common/LiveIndicator';
import { useHosts } from '../hooks/useHosts';
import { formatKigaliRelative } from '../lib/timeUtils';

export default function Hosts() {
  const hosts = useHosts();
  const rows = hosts.data ?? [];
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Hosts</h1>
        <button className="rounded border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700" onClick={() => hosts.refetch()}>Refresh</button>
      </div>
      <div className="grid gap-3 md:grid-cols-4">
        <div className="rounded-md border border-gray-200 bg-white p-3 text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100">Total: {rows.length}</div>
        <div className="rounded-md border border-gray-200 bg-white p-3 text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100">Online: {rows.filter((h: any) => h.status === 'online').length}</div>
        <div className="rounded-md border border-gray-200 bg-white p-3 text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100">Offline: {rows.filter((h: any) => h.status === 'offline').length}</div>
        <div className="rounded-md border border-gray-200 bg-white p-3 text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100">Events today: {rows.reduce((sum: number, h: any) => sum + Number(h.total_events_today || 0), 0).toLocaleString()}</div>
      </div>
      <div className="overflow-x-auto rounded-md border border-gray-200 bg-white dark:border-gray-700 dark:bg-gray-900">
        <table className="w-full min-w-[900px] text-left text-sm">
          <thead className="sticky top-0 z-10 border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800">
            <tr>
              {['Status', 'Hostname', 'System Info', 'Primary IP', 'Primary MAC', 'Agent', 'Last Seen', 'Offline Since', 'Events Today', 'Recent Alerts'].map((h) => <th key={h} className="px-3 py-2 text-xs font-semibold uppercase text-gray-600 dark:text-gray-400">{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((host: any) => (
              <tr key={host.hostname} className="border-b border-gray-100 hover:bg-gray-50 dark:border-gray-800 dark:hover:bg-gray-800/50">
                <td className="px-3 py-2"><LiveIndicator active={host.status === 'online'} /></td>
                <td className="px-3 py-2 font-medium text-gray-900 dark:text-gray-100">{host.hostname}</td>
                <td className="px-3 py-2">
                  <div className="text-gray-900 dark:text-gray-100">{host.os_name || host.os_info || '-'}</div>
                  <div className="text-xs text-gray-500 dark:text-gray-400">Build {host.os_build || '-'} | Kernel {host.os_kernel || '-'}</div>
                  <div className="text-xs text-gray-500 dark:text-gray-400">Arch {host.architecture || '-'} | Host ID {host.host_id || '-'}</div>
                </td>
                <td className="px-3 py-2">
                  <div className="text-gray-900 dark:text-gray-100">{host.primary_ip || host.ip_address || '-'}</div>
                  <details className="text-xs text-gray-500 dark:text-gray-400"><summary>All IPs</summary>{(host.ip_addresses || []).join(', ') || '-'}</details>
                </td>
                <td className="px-3 py-2">
                  <div className="text-gray-900 dark:text-gray-100">{host.primary_mac || '-'}</div>
                  <details className="text-xs text-gray-500 dark:text-gray-400"><summary>All MACs</summary>{(host.mac_addresses || []).join(', ') || '-'}</details>
                </td>
                <td className="px-3 py-2">
                  <div className="text-gray-900 dark:text-gray-100">Winlogbeat {host.agent_version || '-'}</div>
                  <div className="text-xs text-gray-500 dark:text-gray-400">{host.winlogbeat_name || '-'} | {host.agent_id || '-'}</div>
                </td>
                <td className="px-3 py-2 text-gray-700 dark:text-gray-300">{formatKigaliRelative(host.last_seen)}</td>
                <td className="px-3 py-2 text-gray-700 dark:text-gray-300">{formatKigaliRelative(host.offline_since)}</td>
                <td className="px-3 py-2 text-gray-700 dark:text-gray-300">{Number(host.total_events_today || 0).toLocaleString()}</td>
                <td className="px-3 py-2 text-gray-700 dark:text-gray-300">{Number(host.recent_alerts_count || 0).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
