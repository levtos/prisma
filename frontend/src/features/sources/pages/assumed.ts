import { asArray } from '@/features/authoring/model';
import { isObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import type { CurrentSource, SourceItem } from './model';

/** Where a person decides whether a value the device only assumes may count. */
export const assumedHref = (sourceId: string) => `/sources/assumed/${encodeURIComponent(sourceId)}`;

export const acceptsAssumed = (config: Registry, sourceId: string) =>
  asArray(config.sources).filter(isObject).some(row => row.source_id === sourceId && row.accept_assumed_state === true);

/** Off is stored as nothing at all, so an unchanged source stays byte for byte the same. */
export function acceptAssumed(config: Registry, ids: string[], accept: boolean): Registry {
  return { ...config, sources: asArray(config.sources).map(row => {
    if (!isObject(row) || !ids.includes(String(row.source_id)) || (row.accept_assumed_state === true) === accept) return row;
    const { accept_assumed_state: _, ...rest } = row;
    return accept ? { ...rest, accept_assumed_state: true } : rest;
  }) } as Registry;
}

export const sameDevice = (items: SourceItem[], item: SourceItem) =>
  items.filter(entry => entry.id !== item.id && !!item.entityId && entry.entityId === item.entityId && !entry.calendar);

/** Sources that stay unknown for no other reason than the assumption. */
export const refusedAssumptions = (current: CurrentSource[] | undefined) =>
  new Set((current ?? []).filter(row => row.assumed === 'refused').map(row => row.source_id));
