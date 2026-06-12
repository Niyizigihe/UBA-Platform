import { formatDistanceToNow } from 'date-fns';

export function toKigali(isoString?: string | null): Date | null {
  if (!isoString) return null;
  return new Date(isoString);
}

function getKigaliParts(dt: Date): Record<string, string> | null {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Africa/Kigali',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false
    }).formatToParts(dt);

    return parts.reduce<Record<string, string>>((acc, part) => {
      if (part.type !== 'literal') acc[part.type] = part.value;
      return acc;
    }, {});
  } catch {
    return null;
  }
}

export function formatKigali(isoString?: string | null): string {
  const dt = toKigali(isoString);
  if (!dt || Number.isNaN(dt.getTime())) return '-';
  const parts = getKigaliParts(dt);
  if (!parts) return '-';
  const milliseconds = String(dt.getMilliseconds()).padStart(3, '0').slice(0, 2);
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}.${milliseconds}`;
}

export function formatKigaliShort(isoString?: string | null): string {
  const dt = toKigali(isoString);
  if (!dt || Number.isNaN(dt.getTime())) return '-';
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
  if (!dt || Number.isNaN(dt.getTime())) return '-';
  return formatDistanceToNow(dt, { addSuffix: true });
}
