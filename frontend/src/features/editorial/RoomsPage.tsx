import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useNavigate, useSearchParams } from 'react-router';
import { Actions, BackLink, Card, PageHead, SearchField, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Spinner } from '@/components/ui/layout';
import { askContract } from '@/features/ask/ask';
import { asArray, str } from '@/features/authoring/model';
import { contractHref, sourceHref } from '@/features/authoring/ObjectReadLinks';
import { SaveFrame, stateOfError, type SaveState } from '@/features/authoring/SaveFrame';
import { useSources } from '@/features/sources/pages/useSources';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { collect } from '@/lib/byPlace';
import { isObject } from '@/lib/json';
import { confirmSaved } from '@/lib/saved';
import { RoomSelect, useEditorial, useRooms } from './Editorial';
import { areaRoom, roomKey, roomName, sourceRoom, suggestedRoom, type Room } from './model';

interface Entry { id: string; name: string; room: Room; home: Room | null }

/** "Bereiche ändern" for sources and contracts: the same list, one or many at once (#346). */
export default function RoomsPage({ kind }: { kind: 'source' | 'contract' }) {
  const [params] = useSearchParams(); const only = params.get('id'); const navigate = useNavigate(); const client = useQueryClient();
  const { config, items, loading, now } = useSources(); const { entities } = useRooms(); const editorial = useEditorial();
  const [picked, setPicked] = useState<string[]>(only ? [only] : []); const [query, setQuery] = useState('');
  const [room, setRoom] = useState<Room | null>(null); const [home, setHome] = useState(false);
  const [save, setSave] = useState<{ state: SaveState; note?: string; since?: number } | null>(null);
  const back = only ? kind === 'source' ? sourceHref(only) : contractHref(only) : kind === 'source' ? '/sources/devices' : '/contracts/list/all';
  const rows: Entry[] = kind === 'source'
    ? items.map(item => { const entity = entities.find(row => row.entity_id === item.entityId); return { id: item.id, name: item.name, room: sourceRoom(editorial.item({ kind, id: item.id }), entity), home: entity ? areaRoom(entity) : null }; })
    : asArray(config?.contracts).filter(isObject).map(contract => ({ id: str(contract.contract_id), name: askContract(contract, { config, live: null, now }).name, room: editorial.item({ kind, id: str(contract.contract_id) }).room, home: suggestedRoom(config, contract, entities).room }));
  const head = <><BackLink to={back}>{only ? rows.find(row => row.id === only)?.name ?? '' : t(kind === 'source' ? 'ux.sources.tab.mine' : 'ux.contracts.title')}</BackLink><PageHead title={t('ux.rooms.title')} sub={t(`ux.rooms.sub.${kind}`)} /></>;
  if (loading || editorial.isPending) return <>{head}<Spinner /></>;
  const needle = query.trim().toLocaleLowerCase('de'); const word = (entry: Entry) => roomName(entry.room) || t('alpha9.room.none');
  const shown = rows.filter(row => only ? row.id === only : !needle || `${row.name} ${word(row)}`.toLocaleLowerCase('de').includes(needle));
  const marked = rows.filter(row => picked.includes(row.id));
  const target = (row: Entry) => home ? row.home : room && { ...room, name: room.name.trim() };
  const changes = marked.flatMap(row => { const next = target(row); const stored = editorial.item({ kind, id: row.id }).editorial_version > 0; return next && (roomKey(next) !== roomKey(row.room) || kind === 'source' && !stored && !home || home && next.mode !== row.room.mode) ? [{ row, next }] : []; });
  const unnamed = !home && room?.mode === 'manual' && !room.name.trim(); const without = home ? marked.filter(row => !row.home).length : 0;
  const toggle = (ids: string[], on: boolean) => setPicked(on ? [...new Set([...picked, ...ids])] : picked.filter(id => !ids.includes(id)));
  const send = async () => {
    setSave({ state: 'saving', since: Date.now() });
    try {
      await api('editorial/rooms', { method: 'PUT', body: { items: changes.map(({ row, next }) => ({ object: { kind, id: row.id }, expected_editorial_version: editorial.item({ kind, id: row.id }).editorial_version, room: next })) } });
      await client.invalidateQueries({ queryKey: ['editorial'] }); confirmSaved(); setSave(null); setRoom(null); setHome(false);
      if (only) void navigate(back); else setPicked([]);
    } catch (failure) { const special = stateOfError(failure, true); setSave({ state: special === 'unclear' || !special ? 'ready' : special, note: describeError(failure) }); void client.invalidateQueries({ queryKey: ['editorial'] }); }
  };
  return <>
    {head}
    <Stack>
      <Card className="space-y-3">
        <RoomSelect room={room} onChange={next => { setHome(false); setRoom(next); }} home={marked.some(row => row.home) ? { label: marked.length === 1 ? t('ux.rooms.homeOne', { room: marked[0]!.home!.name }) : t('ux.rooms.home'), chosen: home, onChoose: () => setHome(true) } : undefined} />
        {without > 0 && <p className="ux-small">{t(without === 1 ? 'ux.rooms.withoutOne' : 'ux.rooms.without', { count: without })}</p>}
        <Actions><Button variant="primary" disabled={!marked.length || !home && !room || unnamed} disabledReason={t(!marked.length ? 'ux.rooms.pickFirst' : unnamed ? 'ux.rooms.nameFirst' : 'ux.rooms.roomFirst')} onClick={() => setSave({ state: changes.length ? 'ready' : 'same' })}>{t(marked.length > 1 ? 'ux.rooms.check' : 'ux.set.check', { count: marked.length })}</Button></Actions>
      </Card>
      {!only && <>
        <SearchField label={t(`ux.rooms.search.${kind}`)} value={query} onChange={event => setQuery(event.target.value)} />
        {!shown.length && <p className="ux-small" role="status">{t('ux.sources.noMatch')}</p>}
        {collect(shown, word).map(([name, list]) => { const ids = list.map(row => row.id); const all = ids.every(id => picked.includes(id));
          return <Section key={name} title={name} aside={<Button size="sm" onClick={() => toggle(ids, !all)}>{t(all ? 'ux.rooms.none' : 'ux.rooms.all')}</Button>}><Card className="grid gap-x-6 gap-y-1 sm:grid-cols-2">{list.map(row => <Checkbox key={row.id} label={row.name} checked={picked.includes(row.id)} onCheckedChange={on => toggle([row.id], on)} />)}</Card></Section>; })}
      </>}
    </Stack>
    {save && <SaveFrame state={save.state} since={save.since} title={t('ux.rooms.title')} lines={collect(changes, ({ next }) => next.mode === 'none' ? t('alpha9.room.none') : next.name).map(([name, list]) => ({ label: name, text: list.map(({ row }) => row.name).join(', ') }))} note={save.note} onBack={() => setSave(null)} onSave={() => void send()} />}
  </>;
}
