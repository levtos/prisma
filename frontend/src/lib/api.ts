import { hasTranslation, t as uiText } from '@/i18n';
import type { Json } from './json';
import { coolDownRequests, reserveRequest, type Lane } from './request-budget';
import { browserSession, SessionExpired } from './browser-session';

interface LoadMeasurement {
  metric: string;
  value: number;
  threshold: number;
}

/** One structured server finding; paths are JSON Pointers into the submitted document. */
export interface Issue {
  code: string;
  path: string;
  object_id?: string | null;
  message: string;
  parameters?: Record<string, string | null> | null;
}

export type ErrorKind =
  | 'validation'
  | 'conflict'
  | 'auth'
  | 'persistence'
  | 'not_found'
  | 'unavailable'
  | 'rate_limited'
  | 'network'
  | 'request';

export interface ChangedEntry { identity: string; key: string }

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly issues: Issue[];
  readonly kind: ErrorKind;
  readonly changedEntries: ChangedEntry[];
  measurements?: LoadMeasurement[];
  waitSeconds?: number;
  failureReason?: string;
  objectVersion?: { id: string; expected?: number | null; current?: number | null };
  activeRevision?: { expected: number; current: number };
  beforeExecution = false;
  constructor(status: number, code: string, issues: Issue[], detail: string, changedEntries: ChangedEntry[] = []) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.issues = issues;
    this.kind = classify(status, code, issues);
    this.changedEntries = changedEntries;
  }
}

/** Closing a choice dialog ends the action without a failure notice. */
export class ActionCancelled extends Error {}

function classify(status: number, code: string, issues: Issue[]): ErrorKind {
  if (status === 0) return 'network';
  if (issues.length > 0) return 'validation';
  if (status === 409 || code.endsWith('conflict')) return 'conflict';
  if (status === 429) return 'rate_limited';
  if (status === 401 || status === 403) return 'auth';
  if (code === 'persistence_unavailable') return 'persistence';
  if (status === 404) return 'not_found';
  if (status === 503) return 'unavailable';
  return 'request';
}

interface ErrorBody {
  error?: string;
  issues?: Issue[];
  measurements?: LoadMeasurement[];
  wait_seconds?: number;
  failure_reason?: string;
  details?: { location?: (string | number)[]; type?: string }[] | {
    changed_entries?: ChangedEntry[];
    object_id?: string;
    expected_version?: number | null;
    current_version?: number | null;
    expected_revision?: number;
    current_revision?: number;
  };
}

export function issuesFromBody(body: ErrorBody | null | undefined): Issue[] {
  if (!body) return [];
  if (Array.isArray(body.issues) && body.issues.length > 0) return body.issues;
  // Structural Pydantic failures carry only locations; show them at the same field.
  return (Array.isArray(body.details) ? body.details : [])
    .filter((d) => Array.isArray(d.location))
    .map((d) => ({
      code: `schema.${d.type ?? 'invalid'}`,
      path:
        '/' +
        d.location!.map((p) => String(p).replace(/~/g, '~0').replace(/\//g, '~1')).join('/'),
      message: d.type ?? uiText("lib.api.invalid_f1234d"),
    }));
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  interactive?: boolean;
  concurrentDraftRead?: boolean;
  workIntent?: 'action' | 'background';
  onWork?: (phase: string) => void;
}

/** Following a job has its own allowance; the regular state poll yields to everything else. */
function laneOf(path: string, method: string): Lane | 'job' {
  if (method !== 'GET') return 'page';
  if (path.startsWith('work/jobs/')) return 'job';
  return path === 'system/state' ? 'background' : 'page';
}

const workListeners = new Set<() => void>();
/** The server accepted a job: views of running work look now, not at their next slow poll. */
export function onWorkAccepted(listener: () => void): () => void {
  workListeners.add(listener);
  return () => { workListeners.delete(listener); };
}

/** Same-origin call below the (relative) Ingress prefix. No credentials are kept in the browser. */
async function request(path: string, options: RequestOptions, reserved = false): Promise<Response> {
  const method = options.method ?? 'GET';
  const concurrentDraftRead = options.concurrentDraftRead && method === 'GET' && /^registry\/drafts\/[^/]+$/.test(path);
  let response: Response;
  const session = browserSession.snapshotRequest();
  try {
    const lane = laneOf(path, method);
    // Wait for a free slot outside the queue, so a waiting poll never holds back the page.
    if (!reserved && lane !== 'job') await reserveRequest(options.signal, 1, lane);
    const send = async () => {
      await browserSession.waitReady(options.signal, session);
      const result = await fetch(`./api/v1/${path}`, {
        method,
        headers: {
          'X-Authoring-Protocol': '2',
          ...(path.startsWith('management/extensions/v1/') ? { 'X-Prisma-Features': 'extensions.v1' } : {}),
          Prefer: lane === 'job' && path.endsWith('/result') ? 'respond-async, wait=5' : 'respond-async',
          ...(options.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
          ...(options.interactive ? { 'X-Wuschel-Interactive': '1' } : {}),
          ...(options.workIntent ? { 'X-Wuschel-Work-Intent': options.workIntent } : {}),
        },
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
        signal: options.signal,
      });
      browserSession.assertResponse(result, session, 'info');
      return result;
    };
    response = concurrentDraftRead || lane !== 'page' ? await send() : await browserSession.run(send, options.signal);
  } catch (error) {
    if (error instanceof SessionExpired) {
      const message = error.phase === 'reload' ? 'b22.connection.reload' :
        method === 'GET' ? 'b39.connection.recovering' : 'b39.connection.checkWrite';
      throw new ApiError(error.status, 'ingress_session_expired', [], uiText(message));
    }
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError(0, 'network_error', [], uiText("lib.api.der_dienst_ist_nicht_erreichbar_793240"));
  }
  if (!response.ok) {
    const lane = laneOf(path, method);
    if (response.status === 429 && lane !== 'job') await coolDownRequests(response.headers.get('Retry-After'), lane);
    const body = (await response.json().catch(() => null)) as ErrorBody | null;
    const code = body?.error ?? 'invalid_response';
    const error = new ApiError(response.status, code, issuesFromBody(body), `${code} (${response.status})`,
      body?.details && !Array.isArray(body.details) ? body.details.changed_entries ?? [] : []);
    error.measurements = body?.measurements;
    error.waitSeconds = body?.wait_seconds;
    error.failureReason = body?.failure_reason;
    const details = body?.details;
    if (code === 'object_version_conflict' && details && !Array.isArray(details) && details.object_id) {
      error.objectVersion = { id: details.object_id, expected: details.expected_version, current: details.current_version };
    }
    if (code === 'active_revision_conflict' && details && !Array.isArray(details) &&
      typeof details.expected_revision === 'number' && typeof details.current_revision === 'number') {
      error.activeRevision = { expected: details.expected_revision, current: details.current_revision };
    }
    throw error;
  }
  return response;
}

/** How long a read keeps asking for its result while Prisma does not answer at all. */
const READ_PATIENCE_MS = 60_000;

async function awaitWork(response: Response, { method = 'GET', signal, onWork }: RequestOptions): Promise<Response> {
  if (response.status !== 202 || response.headers.get('Preference-Applied') !== 'respond-async') return response;
  const path = response.headers.get('Location') ?? '';
  if (!/^work\/jobs\/[a-f0-9-]{36}$/i.test(path)) throw new ApiError(202, 'invalid_response', [], '');
  workListeners.forEach((listener) => listener());
  // Nobody waits for this answer any more: Prisma need not work it out. Changes always run to their end.
  if (method === 'GET') signal?.addEventListener('abort', () => void request(path, { method: 'DELETE' }, true).catch(() => undefined), { once: true });
  let silentSince = 0;
  for (;;) {
    signal?.throwIfAborted();
    let held = false;
    try {
      const result = await request(`${path}/result`, { signal });
      silentSince = 0;
      held = /\bwait=[1-9]/.test(result.headers.get('Preference-Applied') ?? '');
      if (result.status !== 202) return result;
      if (onWork) {
        const job = await result.json() as { phase: string; save_phase?: string };
        onWork(job.save_phase ?? job.phase);
      }
    } catch (error) {
      if (error instanceof ApiError && error.code === 'work_cancelled') throw new ActionCancelled();
      if (!(error instanceof ApiError) || ![0, 503].includes(error.status) || error.code === 'ingress_session_expired') throw error;
      silentSince ||= Date.now();
      if (method === 'GET' && Date.now() - silentSince > READ_PATIENCE_MS) throw error;
    }
    // The server already waited for the result; without that, ask once a second.
    if (!held) await new Promise(resolve => setTimeout(resolve, 1000));
  }
}

export async function api<T = Json>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await awaitWork(await request(path, options), options);
  if (response.status === 204) return null as T;
  return (await response.json()) as T;
}

/** Reserve both calls before reading the server clock. A short-lived confirmed
 * operation must not spend its validity window waiting for another budget slot.
 * Neither call is replayed; the body callback rechecks the confirmation after waiting. */
export async function apiWithFreshServerTime<T = Json>(path: string, body: (serverTime: string) => unknown, signal?: AbortSignal): Promise<T> {
  await reserveRequest(signal, 2);
  const info = await (await request('info', { signal }, true)).json() as { server_time: string };
  const response = await request(path, { method: 'POST', body: body(info.server_time), signal }, true);
  return (await response.json()) as T;
}

/** Preserve portable format-1 numeric spelling and its historical digests. */
export async function apiText(path: string, options: RequestOptions = {}): Promise<string> {
  return (await awaitWork(await request(path, options), options)).text();
}

const MESSAGES: Record<string, string> = {
  load_protected: uiText('b26.load.rejected'),
  operations_write_failed: uiText('b26.operations.writeFailed'),
  draft_preparation_timeout: uiText('b23.draft.preparationTimeout'),
  catalog_cleanup_conflict: uiText('b20.cleanup.conflict'),
  catalog_cleanup_invalid: uiText('b20.cleanup.invalid'),
  catalog_cleanup_limit: uiText('b20.cleanup.limit'),
  authoring_upgrade_required: uiText('b3.error.authoring_upgrade_required'),
  draft_base_conflict: uiText('b3.error.draft_base_conflict'),
  draft_base_unknown: uiText('b3.error.draft_base_unknown'),
  draft_closed: uiText('b3.error.draft_closed'),
  import_plan_conflict: uiText('codes.import_plan_conflict'),
  catalog_content_conflict: uiText('b3.error.catalog_content_conflict'),
  editorial_version_conflict: uiText('b3.error.editorial_version_conflict'),
  comparison_expired: uiText('b3.error.comparison_expired'),
  confirmation_required: uiText('b3.error.confirmation_required'),
  request_identity_conflict: uiText('b3.error.request_identity_conflict'),
  continuation_version_conflict: uiText('b3.error.continuation_version_conflict'),
  continuation_closed: uiText('b3.error.continuation_closed'),
  continuation_unresolved: uiText('b3.error.continuation_unresolved'),
  continuation_limit: uiText('b3.error.continuation_limit'),
  catalog_definition_conflict: uiText('b3.error.catalog_definition_conflict'),
  invalid_request_id: uiText('b3.error.invalid_request_id'),

  draft_limit: uiText("lib.api.es_sind_bereits_100_entwurfe_vorhanden_entfernen_f89be6"),
  draft_identity_conflict: uiText("lib.api.diese_entwurfs_id_ist_bereits_vergeben_2355ad"),
  sensitive_document: uiText("lib.api.geheimnisse_sind_in_der_konfiguration_nicht_erla_dfcfff"),
  draft_version_conflict:
    uiText("lib.api.der_draft_wurde_zwischenzeitlich_geandert_neu_la_8afab3"),
  active_revision_conflict:
    uiText("lib.api.die_aktive_revision_hat_sich_geandert_stand_neu__b101a1"),
  no_active_registry: uiText("lib.api.es_ist_noch_keine_registry_aktiv_2f47c4"),
  persistence_unavailable: uiText("lib.api.persistenz_derzeit_nicht_erreichbar_es_wurde_nic_1c4a47"),
  ha_discovery_unavailable: uiText("lib.api.home_assistant_entitatsliste_derzeit_nicht_verfu_4a74b1"),
  contract_disabled: uiText("lib.api.der_contract_ist_deaktiviert_225806"),
  revision_not_found: uiText("lib.api.diese_revision_existiert_nicht_011869"),
  evidence_not_found: uiText("lib.api.zu_dieser_referenz_liegt_keine_aufgezeichnete_ev_a4cab9"),
  evidence_outside_retention: uiText('alpha8.retention.evidenceGone'),
  invalid_request: uiText("lib.api.die_anfrage_ist_ungultig_85729c"),
  network_error: uiText("lib.api.der_dienst_ist_nicht_erreichbar_793240"),
  rate_limited: uiText("lib.api.zu_viele_anfragen_weitere_anfragen_warten_diese__545695"),
};

export function describeError(error: unknown, fallback = uiText('alpha9.form.unavailable')): string {
  if (error instanceof ActionCancelled) return '';
  if (error instanceof ApiError) {
    if (error.code === 'ingress_session_expired') return error.message;
    if (error.kind === 'auth') return uiText("lib.api.keine_berechtigung_fur_diese_aktion_a1a527");
    if (error.kind === 'rate_limited') return MESSAGES.rate_limited!;
    if (error.activeRevision) return uiText('b39.preview.revisionConflict', error.activeRevision);
    if (error.objectVersion) {
      const { id, expected, current } = error.objectVersion;
      return uiText('b38.objects.versionConflict', { id, expected: expected ?? '–', current: current ?? '–' });
    }
    if (error.failureReason === 'database_address_refused') return uiText('codes.database_address_refused');
    return MESSAGES[error.code] ?? (hasTranslation(`codes.${error.code}`) ? uiText(`codes.${error.code}`) : fallback);
  }
  return fallback;
}
