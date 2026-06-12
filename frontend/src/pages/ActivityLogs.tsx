import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { formatDistanceToNow } from 'date-fns';
import FilterBar from '../components/common/FilterBar';
import LogTable from '../components/tables/LogTable';
import { exportLogsUrl, type LogEvent } from '../lib/api';
import { useLogs } from '../hooks/useLogs';

export default function ActivityLogs() {
  const [searchParams] = useSearchParams();
  const [filters, setFilters] = useState<Record<string, string>>(() => {
    const search = searchParams.get('search');
    const initial: Record<string, string> = { hide_local_website_visits: 'true' };
    if (search) initial.search = search;
    return initial;
  });
  const [pageSize, setPageSize] = useState(50);
  const [auto, setAuto] = useState(true);
  const params = useMemo(() => {
    const next: Record<string, string | number> = { ...filters, page_size: pageSize };
    const range = filters.timeRange || '24h';
    const amount = Number(range.slice(0, -1));
    const unit = range.slice(-1);
    const ms = unit === 'm' ? amount * 60_000 : unit === 'h' ? amount * 3_600_000 : amount * 86_400_000;
    if (!filters.last_n) next.time_from = new Date(Date.now() - ms).toISOString();
    delete next.timeRange;
    return next;
  }, [filters, pageSize]);
  const logs = useLogs(params);
  const rows: LogEvent[] = logs.data?.logs ?? [];

  return (
    <div className="space-y-4">
      <FilterBar filters={filters} onChange={setFilters} onExport={() => window.location.assign(exportLogsUrl(new URLSearchParams(filters)))} />
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-gray-200 bg-white p-3 text-sm text-gray-700 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-300">
        <div>Showing {rows.length.toLocaleString()} of {Number(logs.data?.total || 0).toLocaleString()} total logs</div>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> Auto-refresh</label>
          <select className="rounded border border-gray-300 bg-white px-2 py-1 text-gray-900 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100" value={pageSize} onChange={(e) => setPageSize(Number(e.target.value))}>
            {[50, 100, 200, 500].map((n) => <option key={n}>{n}</option>)}
          </select>
          <button className="rounded border border-gray-300 bg-white px-3 py-1 text-gray-700 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700" onClick={() => logs.refetch()}>Refresh</button>
          <span>Last refreshed: {logs.dataUpdatedAt ? `${formatDistanceToNow(logs.dataUpdatedAt)} ago` : 'never'}</span>
        </div>
      </div>
      <LogTable logs={rows} />
    </div>
  );
}
