import { useQuery } from '@tanstack/react-query';
import { getHosts } from '../lib/api';

export function useHosts() {
  return useQuery({
    queryKey: ['hosts'],
    queryFn: getHosts,
    staleTime: 30_000,
    refetchInterval: 30_000
  });
}
