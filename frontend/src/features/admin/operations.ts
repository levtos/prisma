import type { WorkState } from '@/features/jobs/state';

export interface OperationSetting {
  key: string; value: number; active_value: number; default: number;
  minimum: number; maximum: number; unit: string; name: string; explanation: string;
  integer: boolean; restart_required: boolean; pending_restart: boolean;
}
export interface OperationSettings { notice: string | null; settings: OperationSetting[] }
/** Proven protection of the Python worker. Codes are translated under `isolation.*`. */
export interface PythonWorkerState {
  level: 'full' | 'basic' | 'locked'; reason: string; busy?: boolean;
  profile: { landlock_abi?: number; seccomp?: boolean; cgroup?: boolean };
  probes: Record<string, boolean>;
  attempts: { level: string; reason: string; probe?: string }[];
}
export interface SystemState {
  python_worker?: PythonWorkerState;
  isolation_probe?: {
    architecture: string | null; kernel: string | null; apparmor_enforced: boolean | null;
    landlock_abi: number | null; seccomp_mode: number | null; cgroup_writable: boolean | null;
    python_enabled: boolean;
  };
  work?: WorkState;
  truth_delayed?: boolean;
  load: { state: 'normal' | 'angespannt' | 'geschützt'; reasons: string[]; metrics: Record<string, number | null>; remaining_hold_ms?: number };
  projection_paused: boolean; retry_notices: string[];
  ready: boolean; publication_confirmed: boolean; publication_seq: number; version: string;
  persistence: string; ha: string; bridge: string; mqtt: string; traber_version: string | null; bridge_version?: string | null; bridge_domain?: 'orbis' | 'traber' | null;
  operations_notice: string | null; startup_attempts: number; startup: Record<string, number>;
  queues: Record<string, { depth: number | null; capacity: number; overflows: number }>;
  event_loop: { lag_ms: number | null; max_lag_ms: number | null };
  commits: { count: number; window_s: number; median_ms: number | null; p95_ms: number | null };
  retries: Record<string, { count: number; consecutive: number; last_error: string | null; last_error_at: string | null; started_at: string | null; warning: boolean }>;
  reasons: string[];
}
