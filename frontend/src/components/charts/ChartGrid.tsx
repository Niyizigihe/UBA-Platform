import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { DndContext, DragEndEvent, closestCenter } from '@dnd-kit/core';
import { SortableContext, arrayMove, rectSortingStrategy, useSortable } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { GripVertical, Plus } from 'lucide-react';
import ChartWidget from './ChartWidget';

const defaults = [
  ['events_over_time', 'Events over time'],
  ['events_by_type', 'Events by type'],
  ['events_by_host', 'Events by host'],
  ['severity_distribution', 'Severity distribution']
];

export default function ChartGrid() {
  const [charts, setCharts] = useState<string[][]>(() => JSON.parse(localStorage.getItem('uba_charts') || 'null') || defaults);
  const [undo, setUndo] = useState<{ chart: string[]; index: number } | null>(null);
  useEffect(() => localStorage.setItem('uba_charts', JSON.stringify(charts)), [charts]);
  function removeChart(index: number) {
    const chart = charts[index];
    setCharts(charts.filter((_, i) => i !== index));
    setUndo({ chart, index });
    window.setTimeout(() => setUndo(null), 5000);
  }
  function restoreChart() {
    if (!undo) return;
    const next = [...charts];
    next.splice(undo.index, 0, undo.chart);
    setCharts(next);
    setUndo(null);
  }
  function handleDragEnd(event: DragEndEvent) {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const oldIndex = charts.findIndex((_, index) => String(index) === active.id);
    const newIndex = charts.findIndex((_, index) => String(index) === over.id);
    if (oldIndex >= 0 && newIndex >= 0) setCharts(arrayMove(charts, oldIndex, newIndex));
  }
  return (
    <div className="relative">
      <div className="mb-3 flex justify-end">
        <button className="flex items-center gap-2 rounded bg-ink px-3 py-2 text-sm text-white dark:bg-blue-600" onClick={() => setCharts([...charts, ['top_users', 'Top users']])}><Plus size={16} /> Add Chart</button>
      </div>
      <DndContext collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
        <SortableContext items={charts.map((_, index) => String(index))} strategy={rectSortingStrategy}>
          <div className="grid gap-4 xl:grid-cols-2">
            {charts.map(([source, title], i) => (
              <SortableChart key={`${source}-${i}`} id={String(i)}>
                <ChartWidget source={source} title={title} onRemove={() => removeChart(i)} />
              </SortableChart>
            ))}
          </div>
        </SortableContext>
      </DndContext>
      {undo && <div className="fixed bottom-4 right-4 z-50 rounded bg-gray-900 px-3 py-2 text-sm text-white shadow">Chart removed. <button className="underline" onClick={restoreChart}>Undo</button></div>}
    </div>
  );
}

function SortableChart({ id, children }: { id: string; children: ReactNode }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id });
  const style = { transform: CSS.Transform.toString(transform), transition, opacity: isDragging ? 0.65 : 1 };
  return (
    <div ref={setNodeRef} style={style} className="relative">
      <button {...attributes} {...listeners} type="button" className="absolute right-12 top-3 z-10 rounded p-1 text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800" title="Drag to reorder">
        <GripVertical size={16} />
      </button>
      {children}
    </div>
  );
}
