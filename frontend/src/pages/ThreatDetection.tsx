import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, BellOff, Brain, CheckCircle, Clock } from 'lucide-react';
import TruncatedCell from '../components/common/TruncatedCell';
import SeverityBadge from '../components/common/SeverityBadge';
import { api, getAlerts, getThreatStats } from '../lib/api';
import { formatKigali } from '../lib/timeUtils';

const statusInfo: Record<string, { label: string; description: string; className: string; icon: JSX.Element }> = {
  open: {
    label: 'Active',
    description: 'Alerts that need attention - new or unreviewed threats',
    className: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
    icon: <AlertTriangle size={14} />
  },
  acknowledged: {
    label: 'Acknowledged',
    description: 'Threats under review - an analyst is investigating',
    className: 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400',
    icon: <Clock size={14} />
  },
  resolved: {
    label: 'Resolved / History',
    description: 'Threats that have been addressed and closed',
    className: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
    icon: <CheckCircle size={14} />
  },
  suppressed: {
    label: 'Suppressed',
    description: 'Alerts silenced temporarily',
    className: 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
    icon: <BellOff size={14} />
  }
};

export default function ThreatDetection() {
  const [status, setStatus] = useState('open');
  const [expanded, setExpanded] = useState<string | null>(null);
  const [form, setForm] = useState<{ id: string; verb: string } | null>(null);
  const [note, setNote] = useState('');
  const qc = useQueryClient();
  const alerts = useQuery({ queryKey: ['alerts', status], queryFn: () => getAlerts({ status }), refetchInterval: 30_000 });
  const stats = useQuery({ queryKey: ['threats', 'stats'], queryFn: getThreatStats, staleTime: 30_000, refetchInterval: 30_000 });
  const action = useMutation({
    mutationFn: ({ id, verb, note }: { id: string; verb: string; note?: string }) => api.post(`/threats/${id}/${verb}`, { note }),
    onMutate: async ({ id }) => {
      await qc.cancelQueries({ queryKey: ['alerts', status] });
      qc.setQueryData(['alerts', status], (old: any) => (old || []).filter((alert: any) => alert.alert_id !== id));
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['alerts'] });
      qc.invalidateQueries({ queryKey: ['threats', 'stats'] });
      setForm(null);
      setNote('');
    }
  });
  const rows = [...(alerts.data ?? [])].sort((a: any, b: any) => new Date(b.triggered_at || b.created_at || 0).getTime() - new Date(a.triggered_at || a.created_at || 0).getTime());
  const stat = stats.data ?? {};
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-4 text-xs text-slate-600 dark:text-slate-300">
        <span className="flex items-center gap-1"><AlertTriangle size={12} className="text-red-500" /> Open - needs review</span>
        <span className="flex items-center gap-1"><Clock size={12} className="text-amber-500" /> Acknowledged - under review</span>
        <span className="flex items-center gap-1"><CheckCircle size={12} className="text-green-500" /> Resolved - closed</span>
        <span className="flex items-center gap-1"><BellOff size={12} className="text-gray-500" /> Suppressed - silenced temporarily</span>
      </div>
      <div className="grid gap-2 md:grid-cols-3">
        {['open', 'acknowledged', 'resolved'].map((s) => <button key={s} className={`rounded border p-3 text-left ${status === s ? 'border-transparent bg-ink text-white' : 'border-line bg-white dark:border-darkLine dark:bg-darkCard'}`} onClick={() => setStatus(s)}><div className="flex items-center gap-2 font-medium">{statusInfo[s].icon}{statusInfo[s].label}</div><div className="mt-1 text-xs opacity-80">{statusInfo[s].description}</div></button>)}
      </div>
      <div className="grid gap-3 md:grid-cols-4">
        {Object.entries({ Open: stat.open, Critical: stat.critical, High: stat.high, Medium: stat.medium, Acknowledged: stat.acknowledged, 'Resolved today': stat.resolved_today, Suppressed: stat.suppressed, 'Total ever': stat.total_ever, 'ML Anomalies': stat.ml_anomalies_open }).map(([label, value]) => <div key={label} className="rounded-md border border-line bg-white p-3 dark:border-darkLine dark:bg-darkCard">{label}: {Number(value || 0).toLocaleString()}</div>)}
      </div>
      {rows.map((alert: any) => (
        <article key={alert.alert_id} className="rounded-md border border-l-4 border-line border-l-red-500 bg-white p-4 dark:border-darkLine dark:bg-darkCard">
          <div className="flex flex-wrap items-center gap-3"><SeverityBadge severity={alert.severity} /><span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs ${statusInfo[alert.status || status]?.className || statusInfo.open.className}`}>{statusInfo[alert.status || status]?.icon}{alert.status || status}</span><strong>{alert.rule_name}</strong>{alert.rule_name === 'ML_ANOMALY_DETECTED' && <span className="inline-flex items-center gap-1 text-sm font-medium text-purple-700 dark:text-purple-400"><Brain size={14} className="text-purple-600" /> Score: {Number(alert.ml_score || 0).toFixed(1)}%</span>}<span className="text-sm text-slate-500">{formatKigali(alert.triggered_at)}</span></div>
          <p className="mt-3 text-sm"><TruncatedCell value={alert.description} maxLen={60} /></p>
          <div className="mt-3 text-sm text-slate-600">User: {alert.affected_user || '-'} | Host: {alert.affected_host || '-'} | Events: {(alert.raw_events || []).length}</div>
          {alert.acknowledged_by && (
            <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-3 dark:border-amber-800 dark:bg-amber-900/20">
              <div className="flex items-center gap-2 text-sm text-amber-700 dark:text-amber-400"><CheckCircle size={14} /> Acknowledged by <strong>{alert.acknowledged_by}</strong> at {formatKigali(alert.acknowledged_at)}</div>
              {alert.notes && <p className="mt-1 pl-5 text-sm text-amber-600 dark:text-amber-300">"{Array.isArray(alert.notes) ? alert.notes.join('; ') : alert.notes}"</p>}
            </div>
          )}
          {alert.resolved_by && (
            <div className="mt-3 rounded-md border border-green-200 bg-green-50 p-3 dark:border-green-800 dark:bg-green-900/20">
              <div className="flex items-center gap-2 text-sm text-green-700 dark:text-green-400"><CheckCircle size={14} /> Resolved by <strong>{alert.resolved_by}</strong> at {formatKigali(alert.resolved_at)}</div>
              {alert.resolved_notes && <p className="mt-1 pl-5 text-sm text-green-600 dark:text-green-300">"{alert.resolved_notes}"</p>}
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            <button className="rounded border border-line px-3 py-1 dark:border-darkLine" onClick={() => setExpanded(expanded === alert.alert_id ? null : alert.alert_id)}>View {(alert.raw_events || []).length} Events</button>
            {status === 'open' && <button className="rounded border border-line px-3 py-1 dark:border-darkLine" onClick={() => setForm({ id: alert.alert_id, verb: 'acknowledge' })}>Acknowledge</button>}
            {status !== 'resolved' && <button className="rounded bg-ink px-3 py-1 text-white" onClick={() => setForm({ id: alert.alert_id, verb: 'resolve' })}>Resolve</button>}
            {status === 'open' && <button className="rounded border border-line px-3 py-1 dark:border-darkLine" onClick={() => action.mutate({ id: alert.alert_id, verb: 'suppress', note: 'Suppressed from UI' })}>Suppress</button>}
          </div>
          {form?.id === alert.alert_id && <div className="mt-3 rounded border border-line p-3 dark:border-darkLine"><label className="text-sm">Reason for {form!.verb}<input className="mt-1 block w-full rounded border border-line px-3 py-2" value={note} onChange={(e) => setNote(e.target.value)} /></label><div className="mt-2 flex gap-2"><button className="rounded bg-ink px-3 py-1 text-white" onClick={() => action.mutate({ id: form!.id, verb: form!.verb, note })}>Confirm {form!.verb}</button><button className="rounded border border-line px-3 py-1 dark:border-darkLine" onClick={() => setForm(null)}>Cancel</button></div></div>}
          {expanded === alert.alert_id && <div className="mt-3 overflow-x-auto rounded border border-line dark:border-darkLine"><table className="min-w-[800px] w-full text-left text-sm"><thead className="sticky top-0 bg-gray-100 dark:bg-gray-800"><tr>{['Time', 'Host', 'User', 'Event ID', 'Description'].map((h) => <th key={h} className="border-b border-line px-3 py-2 dark:border-darkLine">{h}</th>)}</tr></thead><tbody>{(alert.raw_events || []).map((event: any, i: number) => <tr key={i} className="border-b border-line dark:border-darkLine"><td className="px-3 py-2">{event['@timestamp'] || '-'}</td><td className="px-3 py-2">{event.host?.name || event.winlog?.computer_name || '-'}</td><td className="px-3 py-2">{event.winlog?.event_data?.SubjectUserName || event.winlog?.event_data?.TargetUserName || '-'}</td><td className="px-3 py-2">{event.winlog?.event_id || event.event?.code || '-'}</td><td className="px-3 py-2">{event.message || JSON.stringify(event.winlog?.event_data || {})}</td></tr>)}</tbody></table></div>}
        </article>
      ))}
    </div>
  );
}
