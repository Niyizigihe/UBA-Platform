import { useMemo, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { flexRender, getCoreRowModel, getSortedRowModel, useReactTable, type SortingState } from '@tanstack/react-table';
import { useVirtualizer } from '@tanstack/react-virtual';
import { Copy, Eye, X } from 'lucide-react';
import { getUserProfiles, type LogEvent } from '../../lib/api';
import SeverityBadge from '../common/SeverityBadge';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';

export default function LogTable({ logs }: { logs: LogEvent[] }) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const parentRef = useRef<HTMLDivElement>(null);
  const [detail, setDetail] = useState<LogEvent | null>(null);
  const [copied, setCopied] = useState('');
  const [menu, setMenu] = useState<{ x: number; y: number; row: LogEvent } | null>(null);
  const [expandedCell, setExpandedCell] = useState<{ column: string; value: string } | null>(null);
  const [hidden, setHidden] = useState<string[]>(() => JSON.parse(localStorage.getItem('uba_log_hidden_columns') || '[]'));
  const profiles = useQuery({ queryKey: ['user-profiles'], queryFn: getUserProfiles, staleTime: 60_000 });
  const riskMap = useMemo(() => Object.fromEntries((profiles.data || []).map((profile: any) => [profile.username, profile])), [profiles.data]);
  const toggleColumn = (id: string) => {
    const next = hidden.includes(id) ? hidden.filter((item) => item !== id) : [...hidden, id];
    setHidden(next);
    localStorage.setItem('uba_log_hidden_columns', JSON.stringify(next));
  };
  const copy = async (text: string, label = 'Copied!') => {
    await navigator.clipboard.writeText(text);
    setCopied(label);
    window.setTimeout(() => setCopied(''), 2000);
  };
  const columns = useMemo(
    () => [
      { accessorKey: 'timestamp', header: 'Timestamp' },
      { accessorKey: 'host', header: 'Host' },
      { accessorKey: 'username', header: 'Username' },
      { accessorKey: 'event_id', header: 'Event ID' },
      { accessorKey: 'event_type', header: 'Event Type' },
      { accessorKey: 'severity', header: 'Severity', cell: ({ row }: any) => <SeverityBadge severity={row.original.severity} /> },
      { id: 'risk', header: 'Risk Score', cell: ({ row }: any) => <RiskBadge profile={riskMap[row.original.username]} /> },
      { accessorKey: 'ip', header: 'IP/Domain' },
      { accessorKey: 'description', header: 'Description' },
      { id: 'actions', header: 'Actions', cell: ({ row }: any) => <button className="rounded border border-line p-1 dark:border-darkLine" onClick={(event) => { event.stopPropagation(); setDetail(row.original); }}><Eye size={16} /></button> }
    ],
    [riskMap]
  );
  const visibleColumns = useMemo(() => columns.filter((column: any) => !hidden.includes(column.accessorKey || column.id)), [columns, hidden]);
  const columnWidth = (id: string) => ({
    timestamp: '160px',
    host: '140px',
    username: '140px',
    event_id: '100px',
    event_type: '150px',
    severity: '110px',
    risk: '120px',
    ip: '150px',
    description: 'minmax(360px, 1fr)',
    actions: '90px'
  }[id] || '140px');
  const gridTemplateColumns = visibleColumns.map((column: any) => columnWidth(column.accessorKey || column.id)).join(' ');
  const table = useReactTable({ data: logs, columns: visibleColumns, state: { sorting }, onSortingChange: setSorting, getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel() });
  const rows = table.getRowModel().rows;
  const virtualizer = useVirtualizer({ count: rows.length, getScrollElement: () => parentRef.current, estimateSize: () => 42, overscan: 12 });

  return (
    <>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <details className="relative">
          <summary className="cursor-pointer rounded border border-line px-3 py-1 text-sm dark:border-darkLine">Columns</summary>
          <div className="absolute z-20 mt-1 w-56 rounded border border-line bg-white p-2 shadow dark:border-darkLine dark:bg-darkCard">
            {columns.map((column: any) => {
              const id = column.accessorKey || column.id;
              return <label key={id} className="flex items-center gap-2 px-2 py-1 text-sm"><input type="checkbox" checked={!hidden.includes(id)} onChange={() => toggleColumn(id)} /> {column.header}</label>;
            })}
          </div>
        </details>
        <button className="rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={() => copy(logs.map((row) => Object.values(row).join(',')).join('\n'), 'Exported CSV to clipboard')}>Export CSV</button>
        <button className="rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={() => copy(JSON.stringify(logs, null, 2), 'Exported JSON to clipboard')}>Export JSON</button>
      </div>
      <div ref={parentRef} className="h-[620px] w-full overflow-auto rounded-lg border border-gray-200 bg-white dark:border-gray-700 dark:bg-darkCard">
        <table className="w-full min-w-[1200px] text-left text-sm">
          <thead className="sticky top-0 z-10 bg-gray-100 dark:bg-gray-800">
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id} className="grid" style={{ gridTemplateColumns }}>
                {group.headers.map((header) => (
                  <th key={header.id} className="border-b border-line px-3 py-2 font-medium" onClick={header.column.getToggleSortingHandler()}>
                    {flexRender(header.column.columnDef.header, header.getContext())}
                    {header.column.getIsSorted() === 'asc' ? ' ▲' : header.column.getIsSorted() === 'desc' ? ' ▼' : ''}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody style={{ height: `${virtualizer.getTotalSize()}px`, position: 'relative' }}>
            {virtualizer.getVirtualItems().map((virtualRow) => {
              const row = rows[virtualRow.index];
              return (
                <tr key={row.id} className="absolute left-0 grid w-full border-b border-line hover:bg-slate-50 dark:border-darkLine dark:hover:bg-slate-900" style={{ transform: `translateY(${virtualRow.start}px)`, gridTemplateColumns }} onClick={() => setDetail((current) => current?.timestamp === row.original.timestamp ? null : row.original)} onContextMenu={(e) => { e.preventDefault(); setMenu({ x: e.clientX, y: e.clientY, row: row.original }); }}>
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className="group truncate px-3 py-2 text-gray-900 dark:text-gray-100" onDoubleClick={(e) => { e.stopPropagation(); setExpandedCell({ column: cell.column.id, value: String(cell.getValue() ?? '') }); }}>{flexRender(cell.column.columnDef.cell, cell.getContext())}<button className="ml-2 hidden text-blue-600 group-hover:inline" onClick={(e) => { e.stopPropagation(); copy(String(cell.getValue() ?? '')); }}><Copy size={14} /></button></td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {copied && <div className="fixed bottom-4 right-4 z-50 rounded bg-ink px-3 py-2 text-sm text-white">{copied}</div>}
      {menu && <div className="fixed z-50 rounded border border-line bg-white p-1 text-sm shadow dark:border-darkLine dark:bg-darkCard" style={{ left: menu.x, top: menu.y }} onMouseLeave={() => setMenu(null)}>
        <button className="block w-full px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800" onClick={() => copy(JSON.stringify(menu.row.raw, null, 2), 'Copied row JSON')}>Copy row as JSON</button>
        <button className="block w-full px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800" onClick={() => copy(Object.values(menu.row).join(','), 'Copied row CSV')}>Copy row as CSV</button>
        <button className="block w-full px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800" onClick={() => setDetail(menu.row)}>View details</button>
      </div>}
      {expandedCell && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={() => setExpandedCell(null)}>
          <div className="mx-4 w-full max-w-2xl rounded-lg border border-gray-200 bg-white p-6 shadow-xl dark:border-gray-700 dark:bg-gray-900" onClick={(e) => e.stopPropagation()}>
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
          <button className="mb-3 rounded border border-line px-3 py-1" onClick={() => setDetail(null)}>Close</button>
          <h2 className="text-lg font-semibold">{detail.description}</h2>
          <div className="mt-3 flex gap-2 text-sm"><button className="rounded border border-line px-2 py-1" onClick={() => copy(detail.username)}>Filter by user</button><button className="rounded border border-line px-2 py-1" onClick={() => copy(detail.host)}>Filter by host</button><button className="rounded border border-line px-2 py-1" onClick={() => copy(JSON.stringify(detail.raw, null, 2))}>Copy JSON</button></div>
          <SyntaxHighlighter language="json" customStyle={{ marginTop: 16, fontSize: 12 }}>{JSON.stringify(detail.raw, null, 2)}</SyntaxHighlighter>
        </div>
      )}
    </>
  );
}

function RiskBadge({ profile }: { profile?: any }) {
  if (!profile) return <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-700 dark:bg-gray-800 dark:text-gray-400">-</span>;
  const level = profile.risk_level || 'low';
  const styles: Record<string, string> = {
    low: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
    medium: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400',
    high: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
    critical: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'
  };
  return <span className={`rounded-full px-2 py-0.5 text-xs ${styles[level]}`}>{level} {profile.risk_score ?? 0}</span>;
}
