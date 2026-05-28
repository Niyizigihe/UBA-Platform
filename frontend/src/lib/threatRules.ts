import type { Severity } from './api';

export const severityStyles: Record<Severity, string> = {
  critical: 'bg-red-100 text-red-700 ring-red-200',
  high: 'bg-orange-100 text-orange-700 ring-orange-200',
  medium: 'bg-yellow-100 text-yellow-800 ring-yellow-200',
  low: 'bg-blue-100 text-blue-700 ring-blue-200',
  info: 'bg-slate-100 text-slate-600 ring-slate-200'
};

export const rowSeverityStyles: Record<Severity, string> = {
  critical: 'bg-red-50 text-red-700',
  high: 'bg-orange-50 text-orange-700',
  medium: 'bg-yellow-50 text-yellow-800',
  low: 'bg-blue-50 text-blue-700',
  info: 'bg-white text-slate-700'
};
