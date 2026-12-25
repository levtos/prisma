import { hasTranslation, t } from '@/i18n';
import { asArray, asObject, str } from '@/features/authoring/model';
import { openingNoun, sentence } from '@/features/ask/words';
import { contractTitle } from '@/features/contracts/presentation';
import { isObject, type Json, type JsonObject } from '@/lib/json';
import type { BrowserConnectionEvent } from '@/lib/live';
import type { HistoryItem } from '@/lib/types';
import { wholeMinute } from '@/lib/when';
import { eventText, overviewEvents } from './overviewModel';

/** One thing that happened, in one sentence. */
export interface Happened { id: string; at: string; text: string; to?: string; trouble?: boolean }

const usable = (field: JsonObject) => ['valid', 'held'].includes(str(field.status)) && field.value !== null && field.value !== undefined;

/** A sentence for a changed answer, only for types with a fixed meaning. */
function changeText(contract: JsonObject, value: Json | undefined): string | null {
  const typeId = str(contract.type_id); const name = contractTitle(contract, str(contract.contract_id));
  if (typeId === 'opening.single_contact' || typeId === 'opening.dual_contact') {
    if (!hasTranslation(`ux.happened.opening.${str(value)}`)) return null;
    return sentence(t(`ux.happened.opening.${str(value)}`, { name: openingNoun(name)?.the ?? name }));
  }
  const key = typeId === 'day.phase' ? 'phase' : typeId === 'sleep.state_view' ? 'sleep' : typeId === 'presence.household_occupied' ? 'household' : null;
  const full = `ux.happened.${key}.${String(value)}`;
  return key && hasTranslation(full) ? t(full) : null;
}

/** Changed answers from the stored history: an entry counts only when the value really differs from the one before. */
export function changes(history: HistoryItem[], config: JsonObject | null | undefined): Happened[] {
  const contracts = new Map(asArray(config?.contracts).filter(isObject).map(item => [str(item.contract_id), item]));
  const before = new Map<string, unknown>(); const result: Happened[] = [];
  for (const row of [...history].sort((a, b) => Date.parse(str(a.published_at)) - Date.parse(str(b.published_at)))) {
    const id = str(row.contract_id); const contract = contracts.get(id); const field = asObject(asObject(row.fields).value);
    if (!contract || !usable(field)) continue;
    const moment = str(field.since_at) || str(row.published_at); const at = contract.type_id === 'day.phase' ? wholeMinute(moment) : moment; const first = !before.has(id);
    const fresh = first ? !!field.since_at && Math.abs(Date.parse(str(field.since_at)) - Date.parse(str(row.published_at))) < 60_000 : before.get(id) !== field.value;
    before.set(id, field.value);
    if (row.edge) continue;
    const text = fresh ? changeText(contract, field.value) : null;
    if (text && Number.isFinite(Date.parse(at))) result.push({ id: `change-${row.id}`, at, text, to: `/contracts/view/${encodeURIComponent(id)}?view=history` });
  }
  return result;
}

export function happened({ activations = [], history = [], observations = [], connections = [], config }: { activations?: HistoryItem[]; history?: HistoryItem[]; observations?: HistoryItem[]; connections?: BrowserConnectionEvent[]; config: JsonObject | null | undefined }): Happened[] {
  const reported = overviewEvents(activations, history, connections, observations).map(event => ({
    id: event.id, at: event.at, text: eventText(event, config), trouble: /error|stale|disconnected/.test(event.kind),
    to: event.contractId ? `/contracts/view/${encodeURIComponent(event.contractId)}` : event.sourceId ? `/sources/devices?source_id=${encodeURIComponent(event.sourceId)}` : event.revision ? '/changes/versions' : '/settings/connections',
  }));
  return [...reported, ...changes(history, config)].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}
