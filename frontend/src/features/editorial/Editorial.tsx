import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { useActiveRevision, useCapabilities } from '@/lib/queries';
import { asArray } from '@/features/authoring/model';
import { isObject, type JsonObject } from '@/lib/json';
import type { HaEntity, Registry } from '@/lib/types';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { useHaCatalog } from '@/features/sources/useHaCatalog';
import { Button } from '@/components/ui/button';
import { Field, Input, Select } from '@/components/ui/form';
import { MdiIcon } from '@/components/MdiIcon';
import { CATEGORIES, NO_ROOM, areaRoom, categoryIcons, categoryKeys, findMetadata, objectKey, roomKey, safeIcon, suggestedRoom, type Category, type EditorialResponse, type EditorialRow, type ObjectRef, type Room } from './model';

export function useEditorial() {
  const doc = useWorkingDocument();
  const draftId = doc.editing ? doc.draft?.draft_id : undefined;
  const query = useQuery({ queryKey: ['editorial', draftId ?? 'active'], queryFn: () => api<EditorialResponse>(`editorial${draftId ? `?draft_id=${encodeURIComponent(draftId)}` : ''}`), retry: false });
  return { ...query, item: (object: ObjectRef) => findMetadata(query.data, object) };
}
export function CategoryBadge({ category }: { category: Category }) {
  return <span className="inline-flex items-center gap-2 text-sm"><MdiIcon name={categoryIcons[category]} />{t(`alpha9.category.${categoryKeys[category]}`)}</span>;
}
export function RoomBadge({ room }: { room: Room }) {
  return <span className="inline-flex items-center gap-2 text-sm"><MdiIcon name={room.icon} />{room.mode === 'none' ? t('alpha9.room.none') : room.name}</span>;
}
export function CategorySelect({ value, onChange, all = false, label = t('alpha9.category.label') }: { value: Category | ''; onChange: (value: Category | '') => void; all?: boolean; label?: string }) {
  return <Field label={label}>{props => <Select {...props} value={value} onChange={event => onChange(event.target.value as Category | '')}>{all && <option value="">{t('alpha9.category.all')}</option>}{CATEGORIES.map(category => <option key={category} value={category}>{t(`alpha9.category.${categoryKeys[category]}`)}</option>)}</Select>}</Field>;
}
export function EditorialPanel({ object }: { object: ObjectRef }) {
  const [open, setOpen] = useState(false);
  const metadata = useEditorial();
  const src = useAuthoringSource();
  const row = metadata.item(object);
  return <section className="mb-4 rounded-lg border border-line p-4">
    <div className="flex flex-wrap items-center gap-5"><CategoryBadge category={row.category} />{object.kind === 'contract' && <RoomBadge room={row.room} />}</div>
    {row.room.missing && <p className="mt-2 text-sm text-warn">{t('alpha9.room.missing')}</p>}
    {metadata.isError && <p role="alert" className="mt-2 text-sm text-bad">{t('alpha9.editorial.loadFailed')}</p>}
    <details className="mt-2" onToggle={event => setOpen(event.currentTarget.open)}><summary className="cursor-pointer text-sm text-muted">{t(object.kind === 'contract' ? 'alpha9.editorial.change' : 'alpha9.editorial.changeCategory')}</summary>
      {open && (metadata.isPending ? <p className="mt-3 text-sm text-muted">{t('alpha9.editorial.loading')}</p> : !metadata.isError && <EditorialForm key={`${objectKey(object)}:${row.editorial_version}:${src.source}`} row={row} />)}
    </details>
  </section>;
}
/** The one list of rooms, for contracts and sources alike: those of Home Assistant and every name somebody gave. */
export function useRooms(): { areas: Room[]; own: string[]; failed: boolean; entities: HaEntity[] } {
  const ha = useHaCatalog(true, true); const { data } = useEditorial();
  const areas = ha.areas?.map(area => ({ mode: 'manual' as const, area_id: area.area_id, name: area.area_name, icon: safeIcon(area.area_icon), missing: false })) ?? [...new Map(ha.entities.flatMap(entity => { const room = areaRoom(entity); return room ? [[room.area_id!, { ...room, mode: 'manual' as const }] as const] : []; })).values()];
  const own = [...new Set([...data?.items ?? [], ...data?.draft_items ?? []].filter(row => row.room.mode === 'manual' && !row.room.area_id).map(row => row.room.name))];
  return { areas, own: own.sort((a, b) => a.localeCompare(b, 'de')), failed: ha.isError, entities: ha.entities };
}
/** Choosing a room. `home` is the way back to what Home Assistant says. */
export function RoomSelect({ room, onChange, home }: { room: Room | null; onChange: (room: Room | null) => void; home?: { label: string; chosen: boolean; onChoose: () => void } }) {
  const { areas, own, failed } = useRooms(); const [typing, setTyping] = useState(room?.mode === 'manual' && !room.area_id && !room.name);
  const value = home?.chosen ? 'home' : !room ? '' : room.mode === 'none' ? 'none' : room.area_id ? `area:${room.area_id}` : typing || !own.includes(room.name) ? 'custom' : `name:${room.name}`;
  const choose = (next: string) => {
    setTyping(next === 'custom');
    if (next === 'home') home!.onChoose(); else if (next === '') onChange(null); else if (next === 'none') onChange(NO_ROOM);
    else if (next === 'custom') onChange({ ...NO_ROOM, mode: 'manual' });
    else onChange(next.startsWith('name:') ? { ...NO_ROOM, mode: 'manual', name: next.slice(5) } : areas.find(item => `area:${item.area_id}` === next) ?? room);
  };
  return <>
    <Field label={t('alpha9.room.label')}>{props => <Select {...props} value={value} onChange={event => choose(event.target.value)}>
      {value === '' && <option value="">{t('b4.choose')}</option>}
      {home && <option value="home">{home.label}</option>}
      <option value="none">{t('alpha9.room.none')}</option>
      {room?.area_id && !areas.some(item => item.area_id === room.area_id) && <option value={`area:${room.area_id}`}>{room.name}</option>}
      {areas.map(area => <option key={area.area_id} value={`area:${area.area_id}`}>{area.name}</option>)}
      {own.map(name => <option key={name} value={`name:${name}`}>{name}</option>)}
      <option value="custom">{t('alpha9.room.custom')}</option>
    </Select>}</Field>
    {value === 'custom' && room && <Field label={t('ux.rooms.own')} hint={t('ux.rooms.own.hint')}>{props => <Input {...props} value={room.name} maxLength={128} onChange={event => { setTyping(true); onChange({ ...room, name: event.target.value }); }} />}</Field>}
    {failed && <p className="ux-small">{t('alpha9.editorial.haUnavailable')}</p>}
  </>;
}
/** The room of a contract, with the suggestion that follows from its sources. */
export function RoomField({ room, onChange: setRoom, config, contract, disabled }: { room: Room; onChange: (room: Room) => void; config: Registry | null; contract?: JsonObject; disabled?: boolean }) {
  const suggestion = suggestedRoom(config, contract, useRooms().entities);
  return <>
    <RoomSelect room={room} onChange={next => next && setRoom(next)} />
    {suggestion.multiple && <p className="ux-small">{t('alpha9.room.multiple')}</p>}
    {suggestion.room && roomKey(suggestion.room) !== roomKey(room) && <div className="flex flex-wrap items-center gap-3"><p className="ux-small">{t('alpha9.room.suggestion', { room: suggestion.room.name })}</p><Button disabled={disabled} onClick={() => { setRoom(suggestion.room!); }}>{t('alpha9.room.accept')}</Button></div>}
  </>;
}
function EditorialForm({ row }: { row: EditorialRow }) {
  const doc = useWorkingDocument(); const src = useAuthoringSource(); const active = useActiveRevision(); const caps = useCapabilities();
  const client = useQueryClient();
  const [category, setCategory] = useState(row.category); const [room, setRoom] = useState(row.room);
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [saved, setSaved] = useState(false);
  const contract = asArray(src.config?.contracts).filter(isObject).find(item => item.contract_id === row.object.id);
  const existing = row.object.kind === 'contract' ? asArray(active.data?.config?.contracts).filter(isObject).some(item => item.contract_id === row.object.id) : asArray(active.data?.config?.definitions).filter(isObject).some(item => item.type_id === row.object.id) || !!caps.data?.types.some(item => !item.definition && item.type_id === row.object.id);
  const valid = room.mode === 'none' || !!room.name.trim();
  const save = async () => {
    setBusy(true); setError(''); setSaved(false);
    try {
      const draft = existing ? null : await doc.prepareActivation();
      await api('editorial', { method: 'PUT', body: { object: row.object, expected_editorial_version: row.editorial_version, category, room: { ...room, name: room.name.trim() }, ...(draft ? { draft_id: draft.draft_id, draft_version: draft.draft_version } : {}) } });
      setSaved(true); await client.invalidateQueries({ queryKey: ['editorial'] });
    } catch (failure) { setError(describeError(failure)); }
    finally { setBusy(false); }
  };
  return <div className="mt-4 space-y-4">
    <p className="text-sm text-muted">{t(existing ? 'alpha9.editorial.immediate' : 'alpha9.editorial.draft')}</p>
    <fieldset disabled={busy} className="grid max-w-2xl gap-4 sm:grid-cols-2">
      <CategorySelect value={category} onChange={value => setCategory(value || 'other')} />
      {row.object.kind === 'contract' && <>
        <RoomField room={room} config={src.config} contract={contract} disabled={busy} onChange={next => { setRoom(next); setSaved(false); }} />
      </>}
    </fieldset>
    {row.object.kind === 'contract' && <>
      <RoomBadge room={room} />
    </>}
    {error && <p role="alert" className="text-sm text-bad">{error}</p>}{saved && <p role="status" className="text-sm text-ok">{t('alpha9.editorial.saved')}</p>}
    <Button disabled={busy || !valid || active.isPending || caps.isPending || (!existing && !doc.editing)} onClick={() => void save()}>{t('alpha9.editorial.save')}</Button>
  </div>;
}
export { roomKey };
