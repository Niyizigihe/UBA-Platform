import type { Severity } from '../../lib/api';
import { severityStyles } from '../../lib/threatRules';
import { AlertCircle, AlertOctagon, AlertTriangle, Info } from 'lucide-react';

const icons = {
  critical: AlertOctagon,
  high: AlertTriangle,
  medium: AlertCircle,
  low: Info,
  info: Info
};

export default function SeverityBadge({ severity }: { severity: Severity }) {
  const Icon = icons[severity];
  return (
    <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium ring-1 ${severityStyles[severity]}`}>
      <Icon size={14} />
      {severity}
    </span>
  );
}
