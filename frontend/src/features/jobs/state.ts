import { useQuery } from '@tanstack/react-query';
import { useEffect } from 'react';
import { api, onWorkAccepted } from '@/lib/api';
import type { SystemState } from '@/features/admin/operations';

export type WorkPhase = 'waiting' | 'running' | 'finished' | 'failed' | 'cancelled';

export interface WorkJob {
  id: string;
  path: string;
  phase: WorkPhase;
  cancellable?: boolean;
  created_at: string;
  updated_at?: string;
  error: string | null;
  failure_reason?: string;
  status: number | null;
}

export interface WorkState {
  available: boolean;
  jobs: WorkJob[];
  workers?: number;
  cpus?: number;
  needed?: number;
  maximum?: number;
}

const busy = (state: SystemState | undefined) => state?.work?.jobs.some(job => job.phase === 'waiting' || job.phase === 'running') ?? false;

/** Asks closely only while a job runs; `watch` is for pages that show the values themselves. */
export function useOperatingState({ watch = false } = {}) {
  const query = useQuery({
    queryKey: ['system-state'],
    queryFn: ({ signal }) => api<SystemState>('system/state', { signal }),
    refetchInterval: current => busy(current.state.data) ? 2_000 : watch ? 5_000 : 30_000,
    retry: false,
  });
  const { refetch } = query;
  useEffect(() => onWorkAccepted(() => void refetch({ cancelRefetch: false })), [refetch]);
  return query;
}
