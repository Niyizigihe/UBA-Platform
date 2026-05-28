import { useQuery } from '@tanstack/react-query';
import { getBadgeCounts } from '../lib/api';

export function useSidebarBadges() {
  return useQuery({
    queryKey: ['overview', 'badge-counts'],
    queryFn: getBadgeCounts,
    staleTime: 30_000,
    refetchInterval: 30_000
  });
}
