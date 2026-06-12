import { useMemo, useState, type ReactNode } from 'react';
import { Copy, Eye, X } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { getMlPredictions, getSettings, getUserProfiles, type LogEvent } from '../../lib/api';
import SeverityBadge from '../common/SeverityBadge';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import TruncatedCell from '../common/TruncatedCell';
import { formatKigali } from '../../lib/timeUtils';

type Column = {
  id: string;
  header: string;
  width: string;
  render: (row: LogEvent) => ReactNode;
  hiddenByDefault?: boolean;
};

export default function LogTable({ logs }: { logs: LogEvent[] }) {
  const [detail, setDetail] = useState<LogEvent | null>(null);
  const [copied, setCopied] = useState('');
  const [expandedCell, setExpandedCell] = useState<{ column: string; value: string } | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number; row: LogEvent } | null>(null);
  const [sort, setSort] = useState<{ key: string; dir: 'asc' | 'desc' }>({ key: 'timestamp', dir: 'desc' });
  const [hidden, setHidden] = useState<string[]>(() => JSON.parse(localStorage.getItem('uba_log_hidden_columns') || '[]'));

  const profiles = useQuery({ queryKey: ['user-profiles'], queryFn: getUserProfiles, staleTime: 60_000 });
  const settings = useQuery({ queryKey: ['settings'], queryFn: getSettings, staleTime: 30_000 });
  const mlPredictions = useQuery({ queryKey: ['ml-scores-map'], queryFn: getMlPredictions, staleTime: 60_000, enabled: Boolean(settings.data?.ml_enabled) });

  const riskMap = useMemo(() => Object.fromEntries((profiles.data || []).map((profile: any) => [profile.username, profile])), [profiles.data]);
  const mlMap = useMemo(() => Object.fromEntries((mlPredictions.data?.predictions || []).map((profile: any) => [profile.username, profile.ml_score])), [mlPredictions.data]);

  async function copy(text: string, label = 'Copied') {
    await navigator.clipboard.writeText(text);
    setCopied(label);
    window.setTimeout(() => setCopied(''), 2000);
  }

  const columns = useMemo<Column[]>(() => {
    const base: Column[] = [
      { id: 'timestamp', header: 'Timestamp', width: '190px', render: (row) => formatKigali(row.timestamp) },
      { id: 'host', header: 'Host', width: '180px', render: (row) => <span className="uba-cell" title={row.host}>{row.host}</span> },
      { id: 'username', header: 'Username', width: '170px', render: (row) => <span className="uba-cell" title={row.username}>{row.username}</span> },
      { id: 'event_id', header: 'Event ID', width: '90px', render: (row) => row.event_id },
      { id: 'event_type', header: 'Event Type', width: '170px', render: (row) => <span className="uba-cell" title={row.event_type}>{row.event_type}</span> },
      { id: 'severity', header: 'Severity', width: '110px', render: (row) => <SeverityBadge severity={row.severity} /> },
      { id: 'risk', header: 'Risk Score', width: '120px', render: (row) => <RiskBadge profile={riskMap[row.username]} /> },
      { id: 'ip', header: 'IP / Domain', width: '190px', render: (row) => <TruncatedCell value={row.domain || row.ip || '-'} maxLen={28} className="uba-cell" /> },
      { id: 'page_title', header: 'Page Title', width: '180px', render: (row) => <TruncatedCell value={row.page_title || '-'} maxLen={10} className="uba-cell" /> },
      { id: 'url', header: 'Web URL', width: '220px', render: (row) => <TruncatedCell value={row.url || row.exact_url || '-'} maxLen={10} className="uba-cell" /> },
      { id: 'description', header: 'Description', width: '340px', render: (row) => <TruncatedCell value={row.description} maxLen={80} className="uba-cell" /> },
      {
        id: 'actions',
        header: 'Actions',
        width: '90px',
        render: (row) => (
          <button className="rounded border border-line p-1 dark:border-darkLine" onClick={(event) => { event.stopPropagation(); setDetail(row); }}>
            <Eye size={16} />
          </button>
        ),
      },
    ];
    if (settings.data?.ml_enabled) {
      base.splice(7, 0, { id: 'ml_score', header: 'ML Score', width: '105px', render: (row) => <MlScore value={mlMap[row.username]} /> });
    }
    return base;
  }, [mlMap, riskMap, settings.data?.ml_enabled]);

  const visibleColumns = useMemo(() => columns.filter((column) => !hidden.includes(column.id)), [columns, hidden]);

  const sortedLogs = useMemo(() => {
    const next = [...logs];
    next.sort((left, right) => {
      const a = sortableValue(left, sort.key);
      const b = sortableValue(right, sort.key);
      if (a < b) return sort.dir === 'asc' ? -1 : 1;
      if (a > b) return sort.dir === 'asc' ? 1 : -1;
      return 0;
    });
    return next;
  }, [logs, sort]);

  function toggleColumn(id: string) {
    const next = hidden.includes(id) ? hidden.filter((item) => item !== id) : [...hidden, id];
    setHidden(next);
    localStorage.setItem('uba_log_hidden_columns', JSON.stringify(next));
  }

  function setSortKey(key: string) {
    setSort((current) => current.key === key ? { key, dir: current.dir === 'asc' ? 'desc' : 'asc' } : { key, dir: 'desc' });
  }

  return (
    <>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <details className="relative">
          <summary className="cursor-pointer rounded border border-line px-3 py-1 text-sm dark:border-darkLine">Columns</summary>
          <div className="absolute z-20 mt-1 w-56 rounded border border-line bg-white p-2 shadow dark:border-darkLine dark:bg-darkCard">
            {columns.map((column) => (
              <label key={column.id} className="flex items-center gap-2 px-2 py-1 text-sm">
                <input type="checkbox" checked={!hidden.includes(column.id)} onChange={() => toggleColumn(column.id)} /> {column.header}
              </label>
            ))}
          </div>
        </details>
        <button className="rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={() => copy(logs.map((row) => Object.values(row).join(',')).join('\n'), 'Exported CSV to clipboard')}>Export CSV</button>
        <button className="rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={() => copy(JSON.stringify(logs, null, 2), 'Exported JSON to clipboard')}>Export JSON</button>
      </div>

      <div className="w-full overflow-x-auto rounded-lg border border-gray-200 bg-white dark:border-gray-700 dark:bg-darkCard">
        <table data-uba-table className="w-full min-w-[2050px] text-left text-sm">
          <colgroup>
            {visibleColumns.map((column) => <col key={column.id} style={{ width: column.width }} />)}
          </colgroup>
          <thead className="sticky top-0 z-10 bg-gray-50 dark:bg-gray-800">
            <tr>
              {visibleColumns.map((column) => (
                <th
                  key={column.id}
                  className="border-b border-line px-3 py-2 font-medium text-gray-700 dark:border-darkLine dark:text-gray-300"
                  onClick={() => column.id !== 'actions' && setSortKey(column.id)}
                >
                  <div className="flex items-center gap-1">
                    <span>{column.header}</span>
                    {sort.key === column.id && <span>{sort.dir === 'asc' ? '▲' : '▼'}</span>}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sortedLogs.map((row, index) => (
              <tr
                key={`${row.timestamp}-${row.event_id}-${index}`}
                className="border-b border-line hover:bg-slate-50 dark:border-darkLine dark:hover:bg-slate-900"
                onClick={() => setDetail((current) => current?.timestamp === row.timestamp && current?.description === row.description ? null : row)}
                onContextMenu={(event) => {
                  event.preventDefault();
                  setMenu({ x: event.clientX, y: event.clientY, row });
                }}
              >
                {visibleColumns.map((column) => {
                  const rawValue = rawCellValue(row, column.id);
                  return (
                    <td
                      key={column.id}
                      className="group px-3 py-2 text-gray-900 dark:text-gray-100"
                      onDoubleClick={(event) => {
                        event.stopPropagation();
                        setExpandedCell({ column: column.header, value: rawValue });
                      }}
                    >
                      <div className="flex items-center gap-1">
                        <div className="min-w-0 flex-1">{column.render(row)}</div>
                        {column.id !== 'actions' && (
                          <button className="hidden text-blue-600 group-hover:inline dark:text-blue-400" onClick={(event) => { event.stopPropagation(); void copy(rawValue); }}>
                            <Copy size={14} />
                          </button>
                        )}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {copied && <div className="fixed bottom-4 right-4 z-50 rounded bg-ink px-3 py-2 text-sm text-white">{copied}</div>}

      {menu && (
        <div
          className="fixed z-50 rounded border border-line bg-white p-1 text-sm shadow dark:border-darkLine dark:bg-darkCard"
          style={{ left: menu.x, top: menu.y }}
          onMouseLeave={() => setMenu(null)}
        >
          <button className="block w-full px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800" onClick={() => copy(JSON.stringify(menu.row.raw, null, 2), 'Copied row JSON')}>Copy row as JSON</button>
          <button className="block w-full px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800" onClick={() => copy(Object.values(menu.row).join(','), 'Copied row CSV')}>Copy row as CSV</button>
          <button className="block w-full px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800" onClick={() => setDetail(menu.row)}>View details</button>
        </div>
      )}

      {expandedCell && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={() => setExpandedCell(null)}>
          <div className="mx-4 w-full max-w-2xl rounded-lg border border-gray-200 bg-white p-6 shadow-xl dark:border-gray-700 dark:bg-gray-900" onClick={(event) => event.stopPropagation()}>
            <div className="mb-3 flex items-center justify-between">
              <h3 className="font-semibold text-gray-900 dark:text-gray-100">{expandedCell.column}</h3>
              <button className="rounded p-1 hover:bg-gray-100 dark:hover:bg-gray-800" onClick={() => setExpandedCell(null)}><X size={18} /></button>
            </div>
            <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-all rounded bg-gray-50 p-3 text-sm text-gray-700 dark:bg-gray-800 dark:text-gray-300">{expandedCell.value}</pre>
            <button className="mt-3 flex items-center gap-1 text-sm text-blue-600 dark:text-blue-400" onClick={() => copy(expandedCell.value)}><Copy size={14} /> Copy to clipboard</button>
          </div>
        </div>
      )}

      {detail && (
        <div className="fixed inset-y-0 right-0 z-40 w-full max-w-xl overflow-auto border-l border-line bg-white p-4 shadow-xl dark:border-darkLine dark:bg-darkCard">
          <button className="mb-3 rounded border border-line px-3 py-1 dark:border-darkLine" onClick={() => setDetail(null)}>Close</button>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">{detail.description}</h2>
          <div className="mt-3 grid gap-2 text-sm text-gray-700 dark:text-gray-300">
            <div><strong>Timestamp:</strong> {formatKigali(detail.timestamp)}</div>
            <div><strong>Host:</strong> {detail.host || '-'}</div>
            <div><strong>User:</strong> {detail.username || '-'}</div>
            <div><strong>Event:</strong> {detail.event_type || '-'} ({detail.event_id})</div>
            {detail.page_title && <div><strong>Page title:</strong> {detail.page_title}</div>}
            {(detail.exact_url || detail.url) && <div><strong>URL:</strong> {detail.exact_url || detail.url}</div>}
            {(detail.domain || detail.ip) && <div><strong>IP / Domain:</strong> {detail.domain || detail.ip}</div>}
            {detail.file && <div><strong>File:</strong> {detail.file}</div>}
            {detail.path && <div><strong>Path:</strong> {detail.path}</div>}
            {detail.folder && <div><strong>Folder:</strong> {detail.folder}</div>}
            {detail.device_name && <div><strong>Device:</strong> {detail.device_name}</div>}
            {detail.explanation && <div><strong>Explanation:</strong> {detail.explanation}</div>}
          </div>
          <div className="mt-3 flex gap-2 text-sm">
            <button className="rounded border border-line px-2 py-1 dark:border-darkLine" onClick={() => copy(detail.username || '')}>Copy user</button>
            <button className="rounded border border-line px-2 py-1 dark:border-darkLine" onClick={() => copy(detail.host || '')}>Copy host</button>
            <button className="rounded border border-line px-2 py-1 dark:border-darkLine" onClick={() => copy(JSON.stringify(detail.raw, null, 2))}>Copy JSON</button>
          </div>
          <SyntaxHighlighter language="json" customStyle={{ marginTop: 16, fontSize: 12 }}>{JSON.stringify(detail.raw, null, 2)}</SyntaxHighlighter>
        </div>
      )}
    </>
  );
}

function sortableValue(row: LogEvent, key: string): string | number {
  if (key === 'risk') return Number((row as any).risk_score || 0);
  if (key === 'ml_score') return Number((row as any).ml_score || 0);
  if (key === 'timestamp') return new Date(row.timestamp).getTime();
  return String(rawCellValue(row, key)).toLowerCase();
}

function rawCellValue(row: LogEvent, key: string): string {
  switch (key) {
    case 'timestamp': return formatKigali(row.timestamp);
    case 'host': return row.host || '';
    case 'username': return row.username || '';
    case 'event_id': return String(row.event_id ?? '');
    case 'event_type': return row.event_type || '';
    case 'severity': return row.severity || '';
    case 'ip': return row.domain || row.ip || '';
    case 'page_title': return row.page_title || '';
    case 'url': return row.exact_url || row.url || '';
    case 'description': return row.description || '';
    default: return '';
  }
}

function RiskBadge({ profile }: { profile?: any }) {
  if (!profile) return <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-700 dark:bg-gray-800 dark:text-gray-400">-</span>;
  const level = profile.risk_level || 'low';
  const styles: Record<string, string> = {
    low: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
    medium: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400',
    high: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
    critical: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  };
  return <span className={`rounded-full px-2 py-0.5 text-xs ${styles[level]}`}>{level} {profile.risk_score ?? 0}</span>;
}

function MlScore({ value }: { value?: number }) {
  if (value === undefined) return <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-700 dark:bg-gray-800 dark:text-gray-400">-</span>;
  const style = value >= 50 ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400' : value >= 30 ? 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400' : 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400';
  return <span className={`rounded-full px-2 py-0.5 text-xs ${style}`}>{Number(value).toFixed(0)}%</span>;
}
