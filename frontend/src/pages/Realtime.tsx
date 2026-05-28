import { useMemo, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useVirtualizer } from '@tanstack/react-virtual';
import { Area, AreaChart, Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Copy, Eye, Filter, Pause, Play, Radio, Search, ShieldCheck, UserSearch } from 'lucide-react';
import SeverityBadge from '../components/common/SeverityBadge';
import type { LogEvent, Severity } from '../lib/api';
import { getBadgeCounts, getKnownHosts, getStats } from '../lib/api';
import { rowSeverityStyles } from '../lib/threatRules';
import { useWS } from '../providers/WebSocketProvider';
import { formatKigaliShort } from '../lib/timeUtils';

const filters = ['All', 'Critical', 'High', 'Medium+', 'Auth', 'Process', 'File', 'Network'];

export default function Realtime() {
  const [paused, setPaused] = useState(false);
  const [pausedEvents, setPausedEvents] = useState<LogEvent[] | null>(null);
  const [filter, setFilter] = useState('All');
  const [selectedHost, setSelectedHost] = useState('');
  const [searchFilter, setSearchFilter] = useState('');
  const parentRef = useRef<HTMLDivElement>(null);
  const { events: liveEvents, clearEvents, latency } = useWS();
  const stats = useQuery({ queryKey: ['overview', 'stats'], queryFn: getStats, staleTime: 30_000, refetchInterval: 30_000 });
  const badges = useQuery({ queryKey: ['overview', 'badge-counts'], queryFn: getBadgeCounts, staleTime: 30_000, refetchInterval: 30_000 });
  const hosts = useQuery({ queryKey: ['hosts-list'], queryFn: getKnownHosts, staleTime: 30_000, refetchInterval: 30_000 });

  const events = paused ? (pausedEvents || liveEvents) : liveEvents;
  const queuedCount = paused ? Math.max(0, liveEvents.length - (pausedEvents?.length || 0)) : 0;
  const filtered = useMemo(() => events.filter((event) => {
    if (selectedHost && String(event.host || '').toLowerCase() !== selectedHost.toLowerCase()) return false;
    if (searchFilter) {
      const search = searchFilter.toLowerCase();
      const haystack = `${event.description || ''} ${event.username || ''} ${event.host || ''} ${event.ip || ''} ${event.process || ''} ${event.file || ''}`.toLowerCase();
      if (!haystack.includes(search)) return false;
    }
    if (filter === 'All') return true;
    if (filter === 'Critical') return event.severity === 'critical';
    if (filter === 'High') return event.severity === 'high';
    if (filter === 'Medium+') return ['critical', 'high', 'medium'].includes(event.severity);
    if (filter === 'Auth') return String(event.event_type || '').includes('Auth') || [4624, 4625, 4634, 4647, 4648, 4672, 4740].includes(Number(event.event_id));
    if (filter === 'Process') return String(event.event_type || '').includes('Process');
    if (filter === 'File') return String(event.event_type || '').includes('File');
    if (filter === 'Network') return String(event.event_type || '').includes('Network') || String(event.event_type || '').includes('Website') || String(event.event_type || '').includes('Browser');
    return true;
  }), [events, filter, searchFilter, selectedHost]);
  console.log('[Realtime] Events:', events.length, 'Filtered:', filtered.length, 'Types:', [...new Set(events.map((event) => event.event_type))]);
  const virtualizer = useVirtualizer({ count: filtered.length, getScrollElement: () => parentRef.current, estimateSize: () => 46, overscan: 10 });
  const last100 = events.slice(0, 100);
  const severityData = (['critical', 'high', 'medium', 'low', 'info'] as Severity[]).map((severity) => ({ severity, count: last100.filter((event) => event.severity === severity).length }));
  const typeData = Object.entries(last100.reduce((acc, event) => ({ ...acc, [event.event_type]: (acc[event.event_type] || 0) + 1 }), {} as Record<string, number>)).slice(0, 5).map(([type, count]) => ({ type, count }));
  const threats = events.filter((event) => ['critical', 'high'].includes(event.severity)).filter((event) => Date.now() - new Date(event.timestamp).getTime() < 15 * 60_000).slice(0, 50);
  const perMinute = Array.from({ length: 10 }, (_, i) => {
    const start = Date.now() - (9 - i) * 60_000;
    const end = start + 60_000;
    return { minute: `${9 - i}m`, count: events.filter((event) => new Date(event.timestamp).getTime() >= start && new Date(event.timestamp).getTime() < end).length };
  });

  function togglePause() {
    if (paused) {
      setPausedEvents(null);
      setPaused(false);
      return;
    }
    setPausedEvents(liveEvents);
    setPaused(true);
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 2xl:grid-cols-[minmax(0,3fr)_minmax(260px,1fr)_minmax(280px,1fr)]">
        <section className="min-w-0 rounded-md border border-line bg-white dark:border-darkLine dark:bg-darkCard">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-3 dark:border-darkLine">
            <div className="flex items-center gap-2 font-medium"><Radio size={16} className="animate-pulse text-red-500" /> Live Log Stream</div>
            <div className="flex gap-2">
              <button className="flex items-center gap-1 rounded border border-line px-3 py-1 dark:border-darkLine" onClick={togglePause}>{paused ? <Play size={14} /> : <Pause size={14} />}{paused ? 'Resume' : 'Pause'}</button>
              <button className="rounded border border-line px-3 py-1 dark:border-darkLine" onClick={clearEvents}>Clear</button>
            </div>
            {paused && <button className="rounded bg-yellow-100 px-3 py-1 text-sm text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400" onClick={togglePause}>Paused - {queuedCount} new events queued</button>}
          </div>
          <div className="flex flex-wrap gap-2 border-b border-line p-3 dark:border-darkLine">
            <select className="rounded border border-line bg-white px-2 py-1 text-xs text-gray-900 dark:border-darkLine dark:bg-gray-800 dark:text-gray-100" value={selectedHost} onChange={(e) => setSelectedHost(e.target.value)}>
              <option value="">All Hosts</option>
              {(hosts.data || []).map((host: any) => <option key={host.hostname} value={host.hostname}>{host.status === 'online' ? 'Online' : 'Offline'} - {host.hostname}</option>)}
            </select>
            <label className="relative min-w-[220px]"><Search size={14} className="absolute left-2 top-2 text-gray-400" /><input className="w-full rounded border border-line bg-white py-1 pl-7 pr-2 text-xs text-gray-900 dark:border-darkLine dark:bg-gray-800 dark:text-gray-100" placeholder="Search live events" value={searchFilter} onChange={(e) => setSearchFilter(e.target.value)} /></label>
            {filters.map((item) => <button key={item} className={`rounded-full px-3 py-1 text-xs ${filter === item ? 'bg-ink text-white' : 'border border-line dark:border-darkLine'}`} onClick={() => setFilter(item)}>{item}</button>)}
          </div>
          <div className="min-w-0 flex-1 overflow-x-auto">
            <div className="min-w-[980px]">
              <div className="grid grid-cols-[90px_150px_150px_150px_120px_1fr_150px_170px_120px] gap-2 bg-gray-100 px-3 py-2 text-xs font-semibold text-gray-700 dark:bg-gray-800 dark:text-gray-300">
                <span>Time</span><span>Host</span><span>User</span><span>Type</span><span>Severity</span><span>Description</span><span>IP/Domain</span><span>Process/File</span><span>Actions</span>
              </div>
              <div ref={parentRef} className="h-[620px] overflow-auto">
                <div style={{ height: `${virtualizer.getTotalSize()}px`, position: 'relative' }}>
                  {virtualizer.getVirtualItems().map((v) => {
                    const event = filtered[v.index];
                    return (
                      <div key={`${event.timestamp}-${v.index}`} className={`absolute left-0 grid w-full grid-cols-[90px_150px_150px_150px_120px_1fr_150px_170px_120px] gap-2 border-b border-line px-3 py-2 text-sm dark:border-darkLine ${rowSeverityStyles[event.severity]}`} style={{ transform: `translateY(${v.start}px)` }}>
                        <span>{formatKigaliShort(event.timestamp)}</span><span>{event.host}</span><span>{event.username}</span><span>{event.event_type}</span><SeverityBadge severity={event.severity} /><span>{event.description}</span><span>{event.ip || '-'}</span><span>{event.process || event.file || '-'}</span><span className="flex gap-1"><button title="Filter by this host" onClick={() => setSelectedHost(event.host)}><Filter size={14} /></button><button title="Filter by this user" onClick={() => setSearchFilter(event.username || '')}><UserSearch size={14} /></button><button title="Copy JSON" onClick={() => navigator.clipboard.writeText(JSON.stringify(event, null, 2))}><Copy size={14} /></button><button title="View full details" onClick={() => alert(JSON.stringify(event, null, 2))}><Eye size={14} /></button></span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>
        </section>
        <aside className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard">
          <h2 className="font-medium">Live Statistics</h2>
          <div className="mt-4 space-y-3 text-sm">
            <Metric label="Events this session" value={events.length} />
            <Metric label="Events/min" value={events.filter((e) => Date.now() - new Date(e.timestamp).getTime() < 60_000).length} />
            <Metric label="Critical events today" value={stats.data?.critical_alerts || 0} />
            <Metric label="Failed logins today" value={badges.data?.failed_logins_1h || 0} />
            <Metric label="Active hosts" value={`${stats.data?.active_hosts || 0}/${stats.data?.total_hosts || 0}`} />
            <Metric label="WebSocket latency" value={`${latency}ms`} />
          </div>
          <div className="mt-4 grid grid-cols-2 gap-4">
            <MiniChart title="By Severity" data={severityData} dataKey="severity" />
            <MiniChart title="By Type" data={typeData} dataKey="type" />
          </div>
        </aside>
        <aside className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard">
          <h2 className="flex items-center gap-2 font-medium"><Radio size={16} className="animate-pulse text-red-500" /> Live Threat Feed</h2>
          <div className="mt-4 space-y-3">
            {threats.length === 0 && <div className="flex items-center gap-2 text-sm text-slate-500"><ShieldCheck size={16} /> No threats detected</div>}
            {threats.map((event) => <div key={`${event.timestamp}-${event.description}`} className="rounded border border-line p-2 text-sm dark:border-darkLine"><SeverityBadge severity={event.severity} /><div className="mt-1 font-medium">{event.host}</div><div className="text-xs text-slate-500">{formatKigaliShort(event.timestamp)}</div><p className="mt-1">{event.description}</p><button className="mt-2 rounded border border-line px-2 py-1 text-xs dark:border-darkLine">Investigate</button></div>)}
          </div>
        </aside>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <PanelChart title="Events per minute" data={perMinute} type="area" />
        <PanelChart title="Top event types" data={typeData} type="bar" />
      </div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return <div className="flex justify-between gap-3"><span className="text-slate-500">{label}</span><span className="font-medium">{typeof value === 'number' ? value.toLocaleString() : value}</span></div>;
}

function MiniChart({ title, data, dataKey }: { title: string; data: any[]; dataKey: string }) {
  return <div className="h-[120px] min-w-0"><div className="mb-2 text-xs text-slate-500">{title}</div><ResponsiveContainer width="100%" height={96}><BarChart data={data}><XAxis dataKey={dataKey} hide /><YAxis hide /><Tooltip /><Bar dataKey="count" fill="#2563eb" /></BarChart></ResponsiveContainer></div>;
}

function PanelChart({ title, data, type }: { title: string; data: any[]; type: 'area' | 'bar' }) {
  return <div className="rounded-md border border-line bg-white p-3 dark:border-darkLine dark:bg-darkCard"><h3 className="mb-2 font-medium">{title}</h3><ResponsiveContainer width="100%" height={120}>{type === 'area' ? <AreaChart data={data}><XAxis dataKey="minute" /><YAxis /><Tooltip /><Area dataKey="count" stroke="#2563eb" fill="#93c5fd" /></AreaChart> : <BarChart data={data}><XAxis dataKey="type" /><YAxis /><Tooltip /><Bar dataKey="count" fill="#16a34a" /></BarChart>}</ResponsiveContainer></div>;
}
