import { useQuery } from '@tanstack/react-query';
import { Area, AreaChart, Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Brain, FileText, Map as MapIcon, RefreshCw, Search } from 'lucide-react';
import { getAnalyticsFields, getAnalyticsHistogram, getAnalyticsTerms, getAnalyticsTimeline, getKnownUsers, getMlAnalytics, getSettings } from '../lib/api';
import { getUserProfiles } from '../lib/api';
import { formatKigali } from '../lib/timeUtils';
import { SkeletonBlock, SkeletonRows } from '../components/common/Skeleton';
import { useState } from 'react';
import TruncatedCell from '../components/common/TruncatedCell';

export default function Analytics() {
  const [search, setSearch] = useState('');
  const [leftUser, setLeftUser] = useState('');
  const [rightUser, setRightUser] = useState('');
  const hist = useQuery({ queryKey: ['analytics-histogram'], queryFn: getAnalyticsHistogram });
  const terms = useQuery({ queryKey: ['analytics-terms-host'], queryFn: () => getAnalyticsTerms('host.name') });
  const eventTerms = useQuery({ queryKey: ['analytics-terms-event'], queryFn: () => getAnalyticsTerms('winlog.event_id') });
  const fields = useQuery({ queryKey: ['analytics-fields'], queryFn: getAnalyticsFields });
  const users = useQuery({ queryKey: ['users-list'], queryFn: getKnownUsers });
  const profiles = useQuery({ queryKey: ['user-profiles'], queryFn: getUserProfiles });
  const timeline = useQuery({ queryKey: ['analytics-timeline'], queryFn: getAnalyticsTimeline });
  const settings = useQuery({ queryKey: ['settings'], queryFn: getSettings, staleTime: 30_000 });
  const ml = useQuery({ queryKey: ['ml-analytics'], queryFn: getMlAnalytics, enabled: Boolean(settings.data?.ml_enabled), staleTime: 60_000 });
  const profileMap = new Map<string, any>((profiles.data || []).map((profile: any) => [profile.username, profile] as [string, any]));
  const left: any = profileMap.get(leftUser) || null;
  const right: any = profileMap.get(rightUser) || null;
  const chart = (hist.data?.labels || []).map((label: string, i: number) => ({ label, value: hist.data.data[i] }));
  const refresh = () => { hist.refetch(); terms.refetch(); eventTerms.refetch(); fields.refetch(); users.refetch(); timeline.refetch(); };
  function generateReport() {
    const rows = chart.map((r: any) => `<tr><td>${r.label}</td><td>${r.value}</td></tr>`).join('');
    const win = window.open('', '_blank');
    if (!win) return;
    win.document.write(`<!doctype html><html><head><title>UBA Analytics Report</title><style>body{font-family:Arial,sans-serif;padding:24px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:8px;text-align:left}th{background:#f3f4f6}@media print{button{display:none}}</style></head><body><button onclick="window.print()">Print / Save as PDF</button><h1>UBA Analytics Report</h1><p>Generated ${formatKigali(new Date().toISOString())}</p><h2>Event Histogram</h2><table><thead><tr><th>Time Bucket</th><th>Events</th></tr></thead><tbody>${rows}</tbody></table></body></html>`);
    win.document.close();
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-lg font-semibold">Analytics</h1>
        <button className="inline-flex items-center gap-1 rounded border border-line px-3 py-1 text-sm dark:border-darkLine" onClick={refresh}><RefreshCw size={14} /> Refresh</button>
      </div>
      <label className="relative block max-w-xl"><Search size={16} className="absolute left-2 top-3 text-slate-500" /><input className="w-full rounded border border-line bg-white py-2 pl-8 pr-2 text-gray-900 dark:border-darkLine dark:bg-gray-800 dark:text-gray-100" placeholder="Search saved searches, reports, or field values" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
      <section className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard">
        <h2 className="font-medium">Event Explorer</h2>
        <div className="mt-3 grid gap-4 xl:grid-cols-[260px_1fr]">
          <aside className="rounded border border-line p-3 text-sm dark:border-darkLine">
            <h3 className="font-medium">Field List</h3>
            {fields.data?.fields ? fields.data.fields.map((field: any) => <FieldList key={field.field} title={field.label} data={{ labels: field.values.map((v: any) => v.value), data: field.values.map((v: any) => v.count) }} />) : <><FieldList title="host.name" data={terms.data} /><FieldList title="winlog.event_id" data={eventTerms.data} /></>}
          </aside>
          <div className="h-64">{hist.isLoading ? <SkeletonBlock className="h-64" /> : <ResponsiveContainer><BarChart data={chart}><XAxis dataKey="label" hide /><YAxis /><Tooltip /><Bar dataKey="value" fill="#2563eb" /></BarChart></ResponsiveContainer>}</div>
        </div>
      </section>
      <section className="grid gap-4 xl:grid-cols-2">
        <Panel title="User Activity Comparison">
          <div className="grid gap-3 md:grid-cols-2">
            <select className="rounded border border-line bg-white px-3 py-2 dark:border-darkLine dark:bg-gray-800" value={leftUser} onChange={(e) => setLeftUser(e.target.value)}>
              <option value="">Select first user</option>{(users.data || []).map((user: any) => <option key={`a-${user.username}`} value={user.username}>{user.username}</option>)}
            </select>
            <select className="rounded border border-line bg-white px-3 py-2 dark:border-darkLine dark:bg-gray-800" value={rightUser} onChange={(e) => setRightUser(e.target.value)}>
              <option value="">Select second user</option>{(users.data || []).map((user: any) => <option key={`b-${user.username}`} value={user.username}>{user.username}</option>)}
            </select>
          </div>
          <div className="mt-3 overflow-x-auto">
            <table data-uba-table className="min-w-[720px] w-full text-sm">
              <thead className="bg-gray-100 dark:bg-gray-800"><tr><th className="p-2 text-left">Metric</th><th className="p-2 text-left">{leftUser || 'User 1'}</th><th className="p-2 text-left">{rightUser || 'User 2'}</th></tr></thead>
              <tbody>
                {[
                  ['Risk Score', `${left?.risk_score ?? 0} / ${left?.risk_level ?? 'low'}`, `${right?.risk_score ?? 0} / ${right?.risk_level ?? 'low'}`],
                  ['Events Today', left?.events_today ?? 0, right?.events_today ?? 0],
                  ['Failed Logins', left?.failed_logins_today ?? 0, right?.failed_logins_today ?? 0],
                  ['USB Connections', left?.usb_connections_today ?? 0, right?.usb_connections_today ?? 0],
                  ['Open Alerts', left?.open_alerts ?? 0, right?.open_alerts ?? 0],
                  ['Top App', left?.usual_applications?.[0]?.app_name ?? '-', right?.usual_applications?.[0]?.app_name ?? '-'],
                  ['Last Active', left?.last_active ? formatKigali(left.last_active) : '-', right?.last_active ? formatKigali(right.last_active) : '-'],
                ].map(([metric, a, b]) => <tr key={String(metric)} className="border-b border-line dark:border-darkLine"><td className="p-2 font-medium">{metric}</td><td className="p-2">{String(a)}</td><td className="p-2">{String(b)}</td></tr>)}
              </tbody>
            </table>
          </div>
        </Panel>
        <Panel title="Timeline Analysis"><div className="h-56">{timeline.isLoading ? <SkeletonBlock className="h-56" /> : <ResponsiveContainer><AreaChart data={timeline.data?.buckets || []}><XAxis dataKey="time" hide /><YAxis /><Tooltip /><Area dataKey="auth" stackId="1" stroke="#2563eb" fill="#2563eb55" /><Area dataKey="process" stackId="1" stroke="#16a34a" fill="#16a34a55" /><Area dataKey="file" stackId="1" stroke="#ea580c" fill="#ea580c55" /><Area dataKey="network" stackId="1" stroke="#7c3aed" fill="#7c3aed55" /><Area dataKey="usb" stackId="1" stroke="#dc2626" fill="#dc262655" /></AreaChart></ResponsiveContainer>}</div></Panel>
        <Panel title="IP Geolocation Map - Coming Soon"><div className="flex items-center gap-2 text-sm text-slate-500"><MapIcon size={18} /> External IP addresses will be plotted on a world map.</div></Panel>
        <Panel title="Report Generator"><div className="grid gap-2 text-sm"><select className="rounded border border-line bg-white px-3 py-2 text-gray-900 dark:border-darkLine dark:bg-gray-800 dark:text-gray-100"><option>Daily Summary</option><option>User Activity</option><option>Threat Report</option></select><label className="flex items-center gap-2"><input type="checkbox" defaultChecked /> Include event summary</label><label className="flex items-center gap-2"><input type="checkbox" defaultChecked /> Include alerts</label><button onClick={generateReport} className="inline-flex w-fit items-center gap-1 rounded bg-ink px-3 py-2 text-white"><FileText size={14} /> Generate Report</button></div></Panel>
      </section>
      {settings.data?.ml_enabled && ml.data && <section className="grid gap-4 xl:grid-cols-2">
        <Panel title="ML Analysis"><div className="grid gap-4 xl:grid-cols-2"><div className="h-56"><ResponsiveContainer><BarChart data={Object.entries(ml.data.distribution || {}).map(([status, count]) => ({ status, count }))}><XAxis dataKey="status" /><YAxis /><Tooltip /><Bar dataKey="count" fill="#7c3aed" /></BarChart></ResponsiveContainer></div><div className="overflow-x-auto"><table className="min-w-[700px] w-full text-left text-sm"><thead className="bg-gray-100 dark:bg-gray-800"><tr>{['User', 'Host', 'ML Score', 'Status', 'Rule Score', 'Combined', 'Features', 'Last Updated'].map((h) => <th key={h} className="p-2">{h}</th>)}</tr></thead><tbody>{(ml.data.top_flagged || []).map((row: any) => <tr key={row.username} className="border-b border-line dark:border-darkLine"><td className="p-2">{row.username}</td><td className="p-2">{row.host || '-'}</td><td className="p-2">{Number(row.ml_score || 0).toFixed(1)}%</td><td className="p-2">{row.status}</td><td className="p-2">{row.rule_score}</td><td className="p-2">{row.combined}</td><td className="p-2"><details><summary>View</summary><div className="mt-1 text-xs">{Object.entries(row.features || {}).map(([k, v]) => <div key={k}>{k}: {String(v)}</div>)}</div></details></td><td className="p-2"><TruncatedCell value={formatKigali(row.last_updated)} maxLen={60} /></td></tr>)}</tbody></table></div></div></Panel>
        <Panel title="ML Feature Matrix">{(ml.data.feature_matrix || []).length > 1 ? <div className="overflow-x-auto"><table className="min-w-[1000px] w-full text-left text-xs"><thead className="bg-gray-100 dark:bg-gray-800"><tr><th className="p-2">User</th>{Object.keys(ml.data.feature_matrix[0]?.features || {}).map((feature: string) => <th key={feature} className="p-2">{feature}</th>)}</tr></thead><tbody>{ml.data.feature_matrix.map((row: any) => <tr key={row.username} className="border-b border-line dark:border-darkLine"><td className="p-2 font-medium">{row.username}</td>{Object.entries(row.features || {}).map(([feature, value]) => <td key={feature} className="p-2">{String(value)}</td>)}</tr>)}</tbody></table></div> : <div className="text-sm text-slate-500">Need at least 2 users with ML predictions to render the feature matrix.</div>}</Panel>
      </section>}
    </div>
  );
}

function FieldList({ title, data }: { title: string; data: any }) {
  return <div className="mt-3"><div className="text-xs font-semibold text-slate-500">{title}</div>{!data ? <SkeletonRows rows={2} /> : <div className="mt-1 space-y-1">{(data.labels || []).slice(0, 5).map((label: string, i: number) => <button key={label} className="block w-full rounded px-2 py-1 text-left hover:bg-gray-100 dark:hover:bg-gray-800">{label}: {(data.data?.[i] || 0).toLocaleString()}</button>)}</div>}</div>;
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="rounded-md border border-line bg-white p-4 dark:border-darkLine dark:bg-darkCard"><h2 className="mb-3 font-medium">{title}</h2>{children}</section>;
}
