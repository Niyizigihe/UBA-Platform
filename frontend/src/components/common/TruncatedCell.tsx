import { truncate } from '../../lib/textUtils';

export default function TruncatedCell({
  value,
  maxLen = 60,
  className = '',
}: {
  value: string | null | undefined;
  maxLen?: number;
  className?: string;
}) {
  const text = value ?? '-';
  const truncated = truncate(text, maxLen);
  const needsTrunc = text.length > maxLen;
  return (
    <span title={needsTrunc ? text : undefined} className={`${needsTrunc ? 'cursor-help' : 'cursor-default'} ${className}`}>
      {truncated}
    </span>
  );
}
