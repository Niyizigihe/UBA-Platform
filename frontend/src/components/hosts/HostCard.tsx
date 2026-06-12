import LiveIndicator from '../common/LiveIndicator';
import { formatKigaliRelative } from '../../lib/timeUtils';
import TruncatedCell from '../common/TruncatedCell';

export default function HostCard({ host }: { host: any }) {
  return (
    <div className="rounded-md border border-gray-200 bg-white p-3 dark:border-gray-700 dark:bg-gray-900">
      <div className="flex items-center justify-between">
        <div className="font-medium text-gray-900 dark:text-gray-100">{host.hostname}</div>
        <LiveIndicator active={host.status === 'online'} />
      </div>
      <div className="mt-2 space-y-1 text-sm text-gray-600 dark:text-gray-400">
        <div>{host.ip_address || 'No IP'}</div>
        <div><TruncatedCell value={host.os_info || 'Unknown OS'} maxLen={60} /></div>
        <div>{Number(host.total_events_today || 0).toLocaleString()} events today</div>
        {host.max_ml_score !== undefined && host.max_ml_score !== null && <div>Max ML Risk: {host.ml_status || 'NORMAL'} ({Number(host.max_ml_score).toFixed(1)}%)</div>}
        {host.status === 'offline' && host.offline_since && <div>Offline since {formatKigaliRelative(host.offline_since)}</div>}
      </div>
    </div>
  );
}
