import { formatDistanceToNow } from 'date-fns';

export function toKigali(isoString?: string | null): Date | null {
  if (!isoString) return null;
  return new Date(isoString);
}

export function formatKigali(isoString?: string | null): string {
  const dt = toKigali(isoString);
  if (!dt || Number.isNaN(dt.getTime())) return '—';
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Africa/Kigali',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false
  }).format(dt);
}

export function formatKigaliShort(isoString?: string | null): string {
  const dt = toKigali(isoString);
  if (!dt || Number.isNaN(dt.getTime())) return '—';
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Africa/Kigali',
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  }).format(dt);
}

export function formatKigaliRelative(isoString?: string | null): string {
  const dt = toKigali(isoString);
  if (!dt || Number.isNaN(dt.getTime())) return '—';
  return formatDistanceToNow(dt, { addSuffix: true });
}
