import { useState } from 'react';
import { useNavigate } from 'react-router';
import { StateCard } from '@/components/StateCard';
import { DurationField, invalidDurations } from '@/components/SecondsField';
import type { ChangeLine } from '@/components/changeLines';
import { Actions, ButtonLink, Card, Grid, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Input } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { useEditorBase } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { asArray, asObject, str } from '@/features/authoring/model';
import { definitionHref } from '@/features/authoring/ObjectReadLinks';
import { patchObject } from '@/features/authoring/ObjectActions';
import { resolveRef } from '@/features/authoring/usage';
import { useSave } from '@/features/authoring/useSave';
import { CategorySelect, RoomField, useEditorial } from '@/features/editorial/Editorial';
import { categoryKeys, roomKey, type Category, type EditorialRow, type Room } from '@/features/editorial/model';
import { effectiveRule, ownRule } from '@/features/sources/freshness';
import { hasTranslation, t } from '@/i18n';
import { typeName } from '@/features/ask/shipped';
import { deepEqual, isObject, type JsonObject } from '@/lib/json';
import { durationText } from '@/lib/duration';
import type { Registry } from '@/lib/types';
import { definitionOf } from '@/features/ask/why';
import { valuesOf } from './LimitsPage';
import { HoldField, suggestedHold } from './HoldField';
import { detailHref, type Detail } from './useDetail';

/** Every source behind an answer, also those behind other contracts. */
function leafSources(id: string, config: Registry): JsonObject[] {
  const found = new Map<string, JsonObject>(); const seen = new Set<string>();
  const visit = (contractId: string) => {
    if (seen.has(contractId)) return; seen.add(contractId);
    const contract = asArray(config.contracts).filter(isObject).find(row => row.contract_id === contractId);
    for (const input of asArray(contract?.inputs).filter(isObject)) {
      const target = resolveRef(str(input.ref), config);
      if (target?.kind === 'contract') visit(target.id);
      const source = target?.kind === 'source' && asArray(config.sources).filter(isObject).find(row => row.source_id === target.id);
      if (source) found.set(str(source.source_id), source);
    }
  };
  visit(id); return [...found.values()];
}
type Waiting = { kind: 'none' | 'mixed' } | { kind: 'shared'; id: string; name: string; count: number; seconds: number | null } | { kind: 'own'; sources: JsonObject[]; seconds: number };
/** How long a report may be missing. One number only when really one number counts for the whole contract. */
export function waitingOf(id: string, config: Registry): Waiting {
  const sources = leafSources(id, config); const intervals = new Set(sources.map(source => { const rule = effectiveRule(config, source); return rule.mode === 'event_stateful' ? null : Number(rule.interval_s) || null; }));
  const shared = new Set(sources.map(source => { const selection = asObject(source.freshness_selection); return selection.kind === 'shared' ? str(selection.template_id) : ''; }));
  const [template] = shared;
  if (shared.size === 1 && template) {
    const row = asArray(config.freshness_templates).filter(isObject).find(item => item.template_id === template);
    return { kind: 'shared', id: template, name: str(row?.display_name) || template, count: asArray(config.sources).filter(isObject).filter(source => { const selection = asObject(source.freshness_selection); return selection.kind === 'shared' && selection.template_id === template; }).length, seconds: [...intervals][0] ?? null };
  }
  const [seconds] = intervals;
  return intervals.size > 1 ? { kind: 'mixed' } : !seconds ? { kind: 'none' } : [...shared].every(item => !item) ? { kind: 'own', sources, seconds } : { kind: 'mixed' };
}
/** The same registry with a new waiting time, at the one place where it is stored. */
export function withWaiting(config: Registry, waiting: Waiting, seconds: number): Registry {
  if (waiting.kind === 'shared') return { ...config, freshness_templates: asArray(config.freshness_templates).map(row => isObject(row) && row.template_id === waiting.id ? { ...row, rule: { ...asObject(row.rule), interval_s: seconds } } : row) };
  if (waiting.kind !== 'own') return config;
  const ids = new Set(waiting.sources.map(source => source.source_id));
  return { ...config, sources: asArray(config.sources).map(source => isObject(source) && ids.has(source.source_id!) ? ownRule(source, { ...effectiveRule(config, source), interval_s: seconds }) : source) };
}

export function SettingsView({ detail, onMore, onExact }: { detail: Detail; onMore: () => void; onExact: () => void }) {
  const values = valuesOf(detail).length;
  const editorial = useEditorial(); const base = useEditorBase();
  const row = editorial.item({ kind: 'contract', id: detail.id }); const waiting = waitingOf(detail.id, base); const { type_id: type, type_version: version } = detail.contract;
  const template = typeName(str(type), str(definitionOf(detail.config, detail.contract).display_name) || detail.entry?.displayName || '') || (hasTranslation(`fields.${str(type)}`) ? t(`fields.${str(type)}`) : '');
  return <Grid>
    {!detail.entry && detail.types.length > 0 ? <StateCard title={t('ux.set.unknown.title')} text={t('ux.set.unknown.text')} note={t('ux.set.unknown.note')} blocked={{ label: t('ux.set.save'), reason: t('ux.set.unknown.reason') }}><ButtonLink primary to={definitionHref(str(type), Number(version))}>{t('ux.set.unknown.action')}</ButtonLink></StateCard>
      : editorial.isPending ? <Card><Spinner /></Card> : <SettingsForm key={`${detail.id}:${row.editorial_version}`} detail={detail} base={base} row={row} waiting={waiting} />}
    <Section title={t('ux.set.whence')}><Stack><Rows>
      {waiting.kind === 'shared' ? <Row title={t('ux.set.shared')} sub={waiting.seconds ? t(waiting.count === 1 ? 'ux.set.shared.one' : 'ux.set.shared.sub', { span: durationText(waiting.seconds), count: waiting.count }) : t('ux.set.shared.none', { name: waiting.name })} to="/sources/freshness" /> : <Row title={t('ux.set.rules')} to="/sources/freshness" />}
      {values > 0 && <Row title={t('ux.values.link')} sub={t(values === 1 ? 'ux.values.countOne' : 'ux.values.count', { count: values })} to={detailHref(detail.id, 'limits')} />}
      <Row title={template ? t('ux.set.template', { name: template }) : t('ux.set.template.plain')} sub={t('ux.set.template.sub', { version: String(version) })} to={definitionHref(str(type), Number(version))} />
      <Row title={t('ux.set.links')} sub={t('ux.set.links.sub')} to={`/contracts/relations/graph?node=${encodeURIComponent(`contract:${detail.id}`)}`} />
      <Row title={t('ux.set.exact')} sub={t('ux.set.exact.sub')} onClick={onExact} />
      <Row title={t('ux.contract.more')} onClick={onMore} />
    </Rows></Stack></Section>
  </Grid>;
}

/** A held yes needs an answer that is yes or no and does not already run on times of its own. */
const holds = (detail: Detail) => detail.fields.value?.type === 'bool' && !detail.entry?.machine && !isObject(definitionOf(detail.config, detail.contract).machine);
const roomText = (room: Room) => room.mode === 'none' ? t('alpha9.room.none') : room.name;
function SettingsForm({ detail, base, row, waiting }: { detail: Detail; base: Registry; row: EditorialRow; waiting: Waiting }) {
  const navigate = useNavigate(); const back = detailHref(detail.id);
  const saved = str(detail.contract.display_name) || detail.id; const before = waiting.kind === 'shared' || waiting.kind === 'own' ? waiting.seconds : null;
  const [name, setName] = useState(saved); const [category, setCategory] = useState<Category>(row.category); const [room, setRoom] = useState(row.room);
  const kept = typeof detail.contract.hold_s === 'number' ? detail.contract.hold_s : null; const [hold, setHold] = useState(kept);
  const [seconds, setSeconds] = useState(before); const [tried, setTried] = useState(false);
  const roomChanged = roomKey(room) !== roomKey(row.room); const dirty = name !== saved || category !== row.category || roomChanged || seconds !== before || hold !== kept;
  const guard = useEditorGuard(dirty, () => void navigate(back), false, () => undefined);
  const { review, dialog } = useSave(() => guard.finish());
  const check = () => {
    setTried(true); if (!name.trim() || invalidDurations.size) return;
    const patch = { ...name.trim() !== saved ? { display_name: name.trim() } : {}, ...hold !== kept ? { hold_s: hold } : {} };
    let config = Object.keys(patch).length ? patchObject(base, 'contracts', 'contract_id', detail.id, patch) : base;
    if (seconds !== null && seconds !== before) config = withWaiting(config, waiting, seconds);
    const extra: ChangeLine[] = [
      ...roomChanged ? [{ label: t('alpha9.room.label'), text: t('ux.diff.fromTo', { before: roomText(row.room), after: roomText(room) }) }] : [],
      ...category !== row.category ? [{ label: t('ux.set.group'), text: t('ux.diff.fromTo', { before: t(`alpha9.category.${categoryKeys[row.category]}`), after: t(`alpha9.category.${categoryKeys[category]}`) }) }] : [],
    ];
    review({ base, config: deepEqual(base, config) ? base : config, extra, ...(extra.length ? { editorial: { object: row.object, expected_editorial_version: row.editorial_version, category, room } } : {}) });
  };
  return <Card>
    <Field label={t('ux.set.name')} errors={tried && !name.trim() ? [{ code: 'missing', message: t('ux.set.name.missing') }] : []}>{props => <Input {...props} maxLength={128} value={name} onChange={event => setName(event.target.value)} />}</Field>
    <RoomField room={room} onChange={setRoom} config={base} contract={detail.contract} />
    <CategorySelect label={t('ux.set.group')} value={category} onChange={value => value && setCategory(value)} />
    {seconds !== null ? <div className="grid gap-1.5"><DurationField label={t('ux.set.wait')} value={seconds} min={1} onChange={setSeconds} />
      <p className="ux-small">{waiting.kind === 'shared' ? t('ux.set.wait.shared', { count: waiting.count, name: waiting.name }) : waiting.kind === 'own' ? t('ux.set.wait.own', { names: waiting.sources.map(source => str(source.display_name) || str(source.source_id)).join(', ') }) : ''}</p></div>
      : <p className="ux-small">{t(waiting.kind === 'mixed' ? 'ux.set.wait.mixed' : 'ux.set.wait.none')}</p>}
    {(holds(detail) || kept !== null) && <HoldField value={hold} onChange={setHold} suggested={suggestedHold(detail.asked.typeId, `${name} ${saved}`)} />}
    <Actions><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button><Button variant="primary" onClick={check}>{t('ux.set.check')}</Button></Actions>
    {dialog}{guard.confirmation}
  </Card>;
}
