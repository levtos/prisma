import { focusManager, onlineManager } from '@tanstack/react-query';
import { reserveRequest } from './request-budget';

type Phase = 'ready' | 'recovering' | 'reload';
type Probe = 'info' | 'setup/status';
export interface BrowserSessionState {
  visible: boolean;
  blocked: boolean;
  phase: Phase;
  recoveries: number;
}
interface RequestSession { document: number; generation: number }

export class SessionExpired extends Error {
  constructor(readonly status = 401, readonly phase: Phase = 'reload') { super('ingress_session_expired'); }
}

const RECOVERY_WINDOW = 30_000;
const PROBE_TIMEOUT = 5_000;

/** Hold normal requests while a visible document checks whether Ingress is reachable again. */
export class BrowserSession {
  private state: BrowserSessionState = { visible: this.visible(), blocked: false, phase: 'ready', recoveries: 0 };
  private listeners = new Set<() => void>();
  private queue: Promise<void> = Promise.resolve();
  private listening = false;
  private documentVersion = 0;
  private generation = 0;
  private endpoint: Probe = 'info';
  private recoveryTimer?: ReturnType<typeof setTimeout>;
  private probe?: AbortController;
  private deadline = 0;
  private delay = 1000;

  snapshotRequest(): RequestSession { return { document: this.documentVersion, generation: this.generation }; }

  private visible() { return typeof document === 'undefined' || document.visibilityState !== 'hidden'; }
  getSnapshot = () => this.state;
  subscribe = (listener: () => void) => {
    this.listen(); this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  };
  private listen() {
    if (this.listening || typeof document === 'undefined') return;
    this.listening = true;
    document.addEventListener('visibilitychange', this.visibilityChanged);
    window.addEventListener('online', this.visibilityChanged);
    window.addEventListener('offline', this.visibilityChanged);
    this.visibilityChanged();
  }
  private visibilityChanged = () => {
    const visible = this.visible();
    const returned = visible && !this.state.visible;
    this.update(visible, this.state.phase);
    if (!visible) this.stopProbe();
    if (returned && this.state.phase === 'recovering') this.startProbe();
  };
  private update(visible: boolean, phase: Phase, recovered = false) {
    const blocked = phase !== 'ready';
    const changed = visible !== this.state.visible || phase !== this.state.phase || recovered;
    if (changed) this.state = { visible, blocked, phase, recoveries: this.state.recoveries + Number(recovered) };
    focusManager.setFocused(visible && !blocked);
    onlineManager.setOnline(visible && !blocked && (typeof navigator === 'undefined' || navigator.onLine));
    if (changed) this.listeners.forEach(listener => listener());
  }
  private stopProbe() {
    clearTimeout(this.recoveryTimer);
    this.probe?.abort();
    this.probe = undefined;
  }
  private startProbe() {
    this.deadline = Date.now() + RECOVERY_WINDOW;
    this.delay = 1000;
    this.recoveryTimer = setTimeout(() => void this.checkIngress(), 0);
  }
  private async checkIngress() {
    const remaining = this.deadline - Date.now();
    if (remaining <= 0) { this.requireReload(); return; }

    const probe = new AbortController();
    this.probe = probe;
    const timeout = setTimeout(() => probe.abort(), Math.min(remaining, PROBE_TIMEOUT));
    let recovered = false;
    try {
      if (this.endpoint !== 'setup/status') await reserveRequest(probe.signal);
      const response = await fetch(`./api/v1/${this.endpoint}`, {
        method: 'GET', cache: 'no-store', redirect: 'error', headers: { Accept: 'application/json' }, signal: probe.signal,
      });
      recovered = !probe.signal.aborted && response.ok && response.headers.get('Content-Type')?.toLowerCase().includes('application/json') === true;
      void response.body?.cancel().catch(() => undefined);
    } catch {
      // A timeout or transport failure leaves the session in recovery for the next probe.
    } finally { clearTimeout(timeout); }
    if (this.probe !== probe) return;
    this.probe = undefined;
    if (recovered) {
      this.update(this.visible(), 'ready', true);
      return;
    }
    const wait = Math.max(0, Math.min(this.delay, this.deadline - Date.now()));
    this.delay = Math.min(8000, this.delay * 2);
    this.recoveryTimer = setTimeout(() => void this.checkIngress(), wait);
  }

  requireReload() {
    this.stopProbe();
    this.generation++;
    this.update(this.visible(), 'reload');
  }

  assertCurrent(session: RequestSession) {
    if (session.document !== this.documentVersion) throw new DOMException('old_document', 'AbortError');
    if (this.state.blocked || session.generation !== this.generation) throw new SessionExpired(401, this.state.phase);
  }

  assertResponse(response: Response, request: RequestSession, endpoint: Probe) {
    this.assertCurrent(request);
    if (![401, 403].includes(response.status) && !response.headers.get('Content-Type')?.toLowerCase().includes('text/html')) return;
    this.generation++;
    this.endpoint = endpoint;
    this.update(this.visible(), 'recovering');
    if (this.state.visible) this.startProbe();
    throw new SessionExpired(response.status === 403 ? 403 : 401, 'recovering');
  }

  async waitReady(signal?: AbortSignal, request = this.snapshotRequest()): Promise<void> {
    this.listen();
    this.assertCurrent(request);
    if (!this.visible()) await new Promise<void>((resolve, reject) => {
      const cleanup = () => { unsubscribe(); signal?.removeEventListener('abort', abort); };
      const abort = () => { cleanup(); reject(signal?.reason ?? new DOMException('Aborted', 'AbortError')); };
      const unsubscribe = this.subscribe(() => { if (this.state.visible || this.state.blocked) { cleanup(); resolve(); } });
      signal?.addEventListener('abort', abort, { once: true });
      if (signal?.aborted) abort();
    });
    this.assertCurrent(request);
    signal?.throwIfAborted();
  }

  async run<T>(work: () => Promise<T>, signal?: AbortSignal): Promise<T> {
    const request = this.snapshotRequest();
    const previous = this.queue;
    let release!: () => void;
    this.queue = new Promise<void>(resolve => { release = resolve; });
    await previous;
    try {
      await this.waitReady(signal, request);
      return await work();
    } finally { release(); }
  }

  /** Called by the test browser fixture when it creates a fresh page. */
  newDocument() {
    this.stopProbe();
    this.documentVersion++;
    this.queue = Promise.resolve();
    this.update(this.visible(), 'ready');
  }
}

export const browserSession = new BrowserSession();

/** A new backend process reloads this browser once; a failed reload gets a notice. */
export function reloadAfterRestart(epoch: string, reload: () => void = () => location.reload()) {
  const key = 'wuschel.reloadedEpoch';
  try {
    if (sessionStorage.getItem(key) === epoch) { browserSession.requireReload(); return; }
    sessionStorage.setItem(key, epoch);
  } catch { browserSession.requireReload(); return; }
  browserSession.requireReload();
  reload();
}
