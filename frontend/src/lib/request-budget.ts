import { t as uiText } from '@/i18n';
/** Shared by all tabs, reloads and Ingress prefixes on this origin. Only timing
 * metadata is persisted. IndexedDB read/write transactions serialize reservations.
 *
 * Opening the page (`setup/status`) and following an accepted job are never counted:
 * the server keeps separate allowances for them. Regular polls may only use the first
 * half, so there is always room for what you do yourself. */
export type Lane = 'page' | 'background';
interface Budget { sent: number[]; blockedUntil: number; backgroundBlockedUntil?: number }
const WINDOW = 61_000;
/** Stays below the server's 600 per minute and device. */
export const PAGE_LIMIT = 480;
export const BACKGROUND_LIMIT = 240;
let database: Promise<IDBDatabase> | undefined;
/** End times of the waits you can notice; background polls wait silently. */
const waits = new Set<{ until: number }>();
const waitListeners = new Set<() => void>();
export const budgetWaiting = () => waits.size > 0;
export const budgetWaitingUntil = () => waits.size ? Math.max(...Array.from(waits, (wait) => wait.until)) : 0;
export function subscribeBudgetWait(listener: () => void): () => void {
  waitListeners.add(listener);
  return () => { waitListeners.delete(listener); };
}
function notifyWait() { for (const listener of waitListeners) listener(); }

function db(): Promise<IDBDatabase> {
  return database ??= new Promise((resolve, reject) => {
    const request = indexedDB.open('terra.request-budget', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('timing');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => { database = undefined; reject(new Error(uiText("lib.request-budget.gemeinsames_anfragebudget_ist_nicht_verfugbar_b99b92"))); };
  });
}

async function timing(cooldown = 0, count = 1, lane: Lane = 'page'): Promise<number> {
  const connection = await db();
  return new Promise((resolve, reject) => {
    const tx = connection.transaction('timing', 'readwrite');
    const store = tx.objectStore('timing');
    const request = store.get('ingress');
    let wait = 0;
    request.onsuccess = () => {
      const now = Date.now();
      const previous = request.result as Budget | undefined;
      const state: Budget = {
        sent: (previous?.sent ?? []).filter((at) => at > now - WINDOW),
        blockedUntil: Math.max(previous?.blockedUntil ?? 0, cooldown && lane === 'page' ? now + cooldown : 0),
        backgroundBlockedUntil: Math.max(previous?.backgroundBlockedUntil ?? 0, cooldown && lane === 'background' ? now + cooldown : 0),
      };
      const excess = state.sent.length + count - (lane === 'background' ? BACKGROUND_LIMIT : PAGE_LIMIT);
      const blocked = lane === 'background' ? Math.max(state.blockedUntil, state.backgroundBlockedUntil ?? 0) : state.blockedUntil;
      wait = Math.max(0, blocked - now, excess > 0 ? state.sent[excess - 1]! + WINDOW - now : 0);
      if (!cooldown && !wait) state.sent.push(...Array<number>(count).fill(now));
      store.put(state, 'ingress');
    };
    tx.oncomplete = () => resolve(wait);
    tx.onerror = tx.onabort = () => reject(new Error(uiText("lib.request-budget.gemeinsames_anfragebudget_ist_nicht_verfugbar_b99b92")));
  });
}

/** Wait once; while it is visible the interface can say how long it still takes. */
export function holdRequests(ms: number, signal?: AbortSignal, visible = true): Promise<void> {
  const entry = { until: Date.now() + ms };
  if (visible) { waits.add(entry); notifyWait(); }
  return new Promise<void>((resolve, reject) => {
    const abort = () => { clearTimeout(timer); signal?.removeEventListener('abort', abort); reject(new DOMException('Aborted', 'AbortError')); };
    const timer = setTimeout(() => { signal?.removeEventListener('abort', abort); resolve(); }, ms);
    signal?.addEventListener('abort', abort, { once: true });
    if (signal?.aborted) abort();
  }).finally(() => { if (waits.delete(entry)) notifyWait(); });
}

/** Waiting schedules a request once; it never repeats an HTTP operation. */
export async function reserveRequest(signal?: AbortSignal, count = 1, lane: Lane = 'page'): Promise<void> {
  if (!Number.isInteger(count) || count < 1 || count > BACKGROUND_LIMIT) throw new RangeError('invalid_request_count');
  for (;;) {
    signal?.throwIfAborted();
    const wait = await timing(0, count, lane);
    signal?.throwIfAborted();
    if (!wait) return;
    await holdRequests(wait, signal, lane === 'page');
  }
}

/** The server names the seconds left; without them a whole window is assumed. */
export function retryDelay(retryAfter: string | null): number {
  const seconds = retryAfter === null ? NaN : Number(retryAfter);
  const duration = Number.isFinite(seconds) ? seconds * 1000 : retryAfter ? Date.parse(retryAfter) - Date.now() : NaN;
  return Number.isFinite(duration) ? Math.max(1000, duration) : WINDOW;
}

/** 429 pauses all tabs; a refused background poll pauses only further polls. */
export async function coolDownRequests(retryAfter: string | null, lane: Lane = 'page'): Promise<void> {
  await timing(retryDelay(retryAfter), 1, lane);
}
