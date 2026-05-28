import { useQuery } from '@tanstack/react-query';
import { getLogs } from '../lib/api';

export function useLogs(filters: Record<string, unknown>) {
  return useQuery({
    queryKey: ['logs', filters],
    queryFn: () => getLogs(filters),
    staleTime: 0
  });
}
