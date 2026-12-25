import { expect, it } from 'vitest';
import type { JsonObject } from './json';
import { allStates, type Adopted } from './states';
import type { Registry, RevisionRow } from './types';

const contract = (id: string, name: string): JsonObject => ({ contract_id: id, display_name: name });
const config = (contracts: JsonObject[], extra: JsonObject = {}) => ({ contracts, catalogs: [{ catalog_id: 'songs', version: 1, kind: 'map', entries: { a: { text: 'neu' }, b: { text: 'b' } } }], timezone: 'Europe/Berlin', ...extra }) as unknown as Registry;
const now: RevisionRow = { revision: 9, checksum: 'nine', created_at: '2026-05-04T10:00:00Z', config: config([contract('one', 'Heute'), contract('two', 'Zwei')]) };
const adopted: Adopted = {
  collections: { contracts: ['contract_id'], catalogs: ['catalog_id', 'version'] }, catalogs: { 'key-of-songs': ['songs', 1] },
  versions: [
    { revision: 9, at: '2026-05-04T10:00:00Z', actor: { kind: 'ingress', role: 'admin' }, objects: [{ collection: 'contracts', key: 'one', before: contract('one', 'Gestern'), after: contract('one', 'Heute') }] },
    { revision: 8, at: '2026-05-03T10:00:00Z', objects: [{ collection: 'contracts', key: 'two', before: null, after: contract('two', 'Zwei') }, { collection: 'contracts', key: 'gone', before: contract('gone', 'Weg'), after: null }] },
    { revision: 7, at: '2026-05-02T10:00:00Z', entries: 1, objects: [{ collection: 'catalog_entry', catalog: 'key-of-songs', key: 'a', before: { text: 'alt' }, after: { text: 'neu' } }] },
    { revision: 6, at: '2026-05-01T10:00:00Z', operation: 'activate', objects: [{ collection: 'settings', key: 'settings', before: { values: { timezone: 'Europe/Paris' } }, after: { values: { timezone: 'Europe/Berlin', added: 1 } } }] },
  ],
};

it('goes back one adopted change at a time and keeps the stored documents before them', () => {
  const stored = { revision: 5, checksum: 'five', created_at: '2026-04-01T10:00:00Z', config: config([]) };
  const states = allStates([stored], { ...now, config: { ...now.config, added: 1 } as unknown as Registry }, adopted);
  expect(states.map(row => row.revision)).toEqual([9, 8, 7, 6, 5]);
  const names = (index: number) => (states[index]!.config.contracts as JsonObject[]).map(row => row.display_name);
  expect([names(0), names(1), names(2)]).toEqual([['Heute', 'Zwei'], ['Gestern', 'Zwei'], ['Gestern', 'Weg']]);
  const text = (index: number) => ((states[index]!.config.catalogs as JsonObject[])[0]!.entries as Record<string, JsonObject>).a!.text;
  expect([text(2), text(3)]).toEqual(['neu', 'alt']);
  expect(states[3]!.config).toHaveProperty('added', 1);
  expect(states[0]).toMatchObject({ checksum: 'nine', actor: { kind: 'ingress' } });
  expect(now.config.contracts).toHaveLength(2);
});

it('changes nothing while Prisma still stores whole states', () => {
  expect(allStates([now], now, { collections: {}, catalogs: {}, versions: [] })).toEqual([now]);
});
