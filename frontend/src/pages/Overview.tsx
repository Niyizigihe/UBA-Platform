import { useQuery } from '@tanstack/react-query';
import { Line, LineChart, ResponsiveContainer } from 'recharts';
import { Brain } from 'lucide-react';
import ChartGrid from '../components/charts/ChartGrid';
import HostCard from '../components/hosts/HostCard';
import { getSparklines, getStats } from '../lib/api';
import { useHosts } from '../hooks/useHosts';
import { formatKigali } from '../lib/timeUtils';

export default function Overview() {
  const stats = useQuery({ queryKey: ['stats'], queryFn: getStats, staleTime: 10_000, refetchInterval: 30_000 });
  const spark = useQuery({ queryKey: ['overview', 'sparklines'], queryFn: getSparklines, staleTime: 30_000, refetchInterval: 30_000 });
  const hosts = useHosts();
  const cards = [
    ['Total Logs Today', stats.data?.total_logs_today],
    ['Active Hosts', stats.data?.active_hosts],
    ['Open Alerts', stats.data?.open_alerts],
    ['Critical Alerts', stats.data?.critical_alerts],
    ['Logs/min', stats.data?.logs_per_minute],
    ['Last Log Received', formatKigali(stats.data?.last_log_received)]
  ];
  return (
    <div className="space-y-6">
      <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
        {cards.map(([label, value], index) => {
          const keys = ['events', 'events', 'threats', 'threats', 'events', 'events'];
          const values = (spark.data?.[keys[index]] || []).map((count: number, i: number) => ({ i, count }));
          const today = values.at(-1)?.count || 0;
          const yesterday = values.at(-2)?.count || 0;
          const pct = yesterday ? Math.round(((today - yesterday) / yesterday) * 100) : 0;
          return <div key={label} className="rounded-md border border-line bg-white p-4"><div className="text-xs text-slate-500">{label}</div><div className="mt-2 text-xl font-semibold">{typeof value === 'number' ? value.toLocaleString() : value || '-'}</div><div className={`mt-1 text-xs ${pct >= 0 ? 'text-green-600' : 'text-red-600'}`}>{pct >= 0 ? '+' : ''}{pct}% vs yesterday</div><div className="mt-2 h-10"><ResponsiveContainer width="100%" height="100%"><LineChart data={values}><Line type="monotone" dataKey="count" dot={false} stroke="#2563eb" strokeWidth={2} /></LineChart></ResponsiveContainer></div></div>;
        })}
        {stats.data?.ml_enabled && <div className="rounded-lg border border-purple-200 bg-purple-50 p-4 dark:border-purple-800 dark:bg-purple-950/30"><div className="mb-1 flex items-center gap-2"><Brain size={16} className="text-purple-600 dark:text-purple-400" /><span className="text-sm font-medium text-purple-700 dark:text-purple-400">ML Anomalies</span></div><div className="text-2xl font-bold text-purple-700 dark:text-purple-300">{stats.data?.ml_anomaly_count ?? 0}</div><div className="mt-1 text-xs text-purple-500">users flagged by ML model</div></div>}
      </div>
      <section>
        <h2 className="mb-3 font-semibold">Host Status</h2>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">{(hosts.data ?? []).map((host: any) => <HostCard key={host.hostname} host={host} />)}</div>
      </section>
      <ChartGrid />
    </div>
  );
}
