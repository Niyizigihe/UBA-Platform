import html2canvas from 'html2canvas';
import { memo, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Download, Maximize2, X } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { getChart } from '../../lib/api';
import { formatKigaliShort } from '../../lib/timeUtils';

const colors = ['#2563eb', '#dc2626', '#f59e0b', '#16a34a', '#7c3aed', '#0891b2'];

function ChartWidget({ source, title, onRemove }: { source: string; title: string; onRemove?: () => void }) {
  const [type, setType] = useState<'line' | 'bar' | 'pie'>('bar');
  const [expanded, setExpanded] = useState(false);
  const ref = useRef<HTMLElement>(null);
  const query = useQuery({
    queryKey: ['chart', source],
    queryFn: () => getChart({ chart_type: source, time_range: '24h' }),
    staleTime: 60_000,
    refetchInterval: false,
    retry: 1,
  });
  const data = (query.data?.labels ?? []).map((label: string, i: number) => ({ label, value: query.data.datasets[0].data[i] }));
  async function downloadPng() {
    if (!ref.current) return;
    const canvas = await html2canvas(ref.current, { backgroundColor: null });
    const link = document.createElement('a');
    link.download = `${source}.png`;
    link.href = canvas.toDataURL('image/png');
    link.click();
  }
  const chart = (
    <>
      <div className={expanded ? 'h-[75vh]' : 'h-72'}>
        <ResponsiveContainer>
          {type === 'pie' ? (
            <PieChart><Pie data={data} dataKey="value" nameKey="label">{data.map((_: any, i: number) => <Cell key={i} fill={colors[i % colors.length]} />)}</Pie><Tooltip /></PieChart>
          ) : type === 'line' ? (
            <LineChart data={data}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="label" hide /><YAxis /><Tooltip /><Line dataKey="value" stroke="#2563eb" /></LineChart>
          ) : (
            <BarChart data={data}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="label" hide /><YAxis /><Tooltip /><Bar dataKey="value" fill="#2563eb" /></BarChart>
          )}
        </ResponsiveContainer>
      </div>
      <div className="mt-2 text-xs text-slate-500">Last updated: {formatKigaliShort(new Date().toISOString())}</div>
    </>
  );
  return (
    <section ref={ref} className="rounded-md border border-line bg-white p-3 dark:border-darkLine dark:bg-darkCard">
      <div className="mb-3 flex items-center justify-between">
        <input className="bg-transparent font-medium outline-none" defaultValue={title} />
        <div className="flex items-center gap-2">
          <button className="rounded border border-line p-1 text-xs dark:border-darkLine" onClick={downloadPng} title="Download PNG"><Download size={16} /></button>
          <button className="rounded border border-line p-1 text-xs dark:border-darkLine" onClick={() => setExpanded(true)} title="Fullscreen"><Maximize2 size={16} /></button>
          {onRemove && <button className="rounded border border-line p-1 text-xs dark:border-darkLine" onClick={onRemove} title="Remove chart"><X size={16} /></button>}
          <select className="rounded border border-line bg-transparent px-2 py-1 text-sm dark:border-darkLine" value={type} onChange={(e) => setType(e.target.value as any)}>
            <option value="bar">Bar</option>
            <option value="line">Line</option>
            <option value="pie">Pie</option>
          </select>
        </div>
      </div>
      {chart}
      {expanded && <div className="fixed inset-0 z-50 bg-black/60 p-6" onClick={() => setExpanded(false)}><div className="h-full rounded-md bg-white p-4 dark:bg-darkCard" onClick={(e) => e.stopPropagation()}><div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">{title}</h2><button className="rounded border border-line p-1 dark:border-darkLine" onClick={() => setExpanded(false)}><X size={18} /></button></div>{chart}</div></div>}
    </section>
  );
}

export default memo(ChartWidget);
