import { api, ApiError } from './api';

const storageKey = () => `prisma.save-jobs:${location.pathname}`;
const isJobId = (id: string) => /^[a-f0-9-]{36}$/i.test(id);

export function pendingSaveJobs(): string[] {
  try {
    const stored: unknown = JSON.parse(sessionStorage.getItem(storageKey()) ?? '[]');
    return Array.isArray(stored) ? stored.filter((id): id is string => typeof id === 'string' && isJobId(id)) : [];
  } catch {
    return [];
  }
}

function track(id: string, pending: boolean) {
  try {
    const jobs = pendingSaveJobs().filter(item => item !== id);
    if (pending) jobs.push(id);
    sessionStorage.setItem(storageKey(), JSON.stringify(jobs));
  } catch {
    // The active request can still use its known job ID.
  }
}

export function forgetSaveJob(id: string) { track(id, false); }

export function uncertainSave(error: unknown) {
  return error instanceof ApiError && ([0, 502, 503, 504].includes(error.status) || error.code === 'ingress_session_expired');
}

export async function savedResult<T>(id: string, onWork?: (phase: string) => void, signal?: AbortSignal): Promise<T> {
  return api<T>(`work/jobs/${id}/result`, { onWork, signal });
}

export async function saveJob<T>(path: string, id: string, body: unknown, onWork?: (phase: string) => void): Promise<T> {
  track(id, true);
  onWork?.('waiting');
  try {
    const result = await api<T>(path, { method: 'POST', body, interactive: true, onWork });
    onWork?.('finished');
    track(id, false);
    return result;
  } catch (error) {
    if (!uncertainSave(error)) {
      track(id, false);
      throw error;
    }
    onWork?.('reconnecting');
    let missing = 0;
    let replayed = false;
    for (;;) {
      try {
        const result = await savedResult<T>(id, onWork);
        onWork?.('finished');
        track(id, false);
        return result;
      } catch (recovery) {
        if (recovery instanceof ApiError && recovery.status === 404 && !replayed) {
          if (++missing >= 3) {
            replayed = true;
            try {
              const result = await api<T>(path, { method: 'POST', body, interactive: true, onWork });
              onWork?.('finished');
              track(id, false);
              return result;
            } catch (replay) {
              if (!uncertainSave(replay) && !(replay instanceof ApiError && replay.code === 'job_identity_conflict')) {
                track(id, false);
                throw replay;
              }
            }
          }
          await new Promise(resolve => setTimeout(resolve, 750));
          continue;
        }
        if (!uncertainSave(recovery)) {
          track(id, false);
          throw recovery;
        }
        await new Promise(resolve => setTimeout(resolve, 1500));
      }
    }
  }
}
