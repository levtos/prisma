import { useState } from 'react';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { Actions, Row, Rows, SearchField } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { ClassField, classLabel, type ClassDefinition, type ClassValue } from '../ClassFields';
import { appLabel, compatibleParent, kindLabel, kinds, kindsAbove, nameOf, originLabel, useSearchText, useTitles, type Kind, type LibraryCatalog, type Origin, type Title, type Values } from './data';

export const className = (definition: ClassDefinition) => definition.class_key === 'light_look' ? t('mediathek.lightLook') : definition.display_name;
/** What an effect does, in words; the names come from the files and say little on their own. */
export const classHelp = (key: string) => key === 'content' ? t('mediathek.contentHelp')
  : key === 'volume_offset' ? t('mediathek.volumeHelp') : '';

/** The known apps as suggestions; any other name may be typed. */
export function AppField({ id, value, known, onChange, disabled, hint }: {
  id: string; value: string; known?: Record<string, string | null>; onChange: (value: string) => void; disabled?: boolean; hint?: string;
}) {
  const names = [...new Set(Object.values(known ?? {}).filter((name): name is string => !!name))].sort((a, b) => a.localeCompare(b, 'de'));
  return <>
    <Field label={t('mediathek.app')} hint={hint}>{props => <Input {...props} list={id} value={value} maxLength={1024}
      disabled={disabled} onChange={event => onChange(event.target.value)} />}</Field>
    <datalist id={id}>{names.map(name => <option key={name} value={name} />)}</datalist>
  </>;
}

export const matchesKind = (key: string, kind?: Kind) => {
  if (key === 'sound_mode') return kind !== 'music' && kind !== 'music_video' && kind !== 'radio';
  if (key === 'game_kind' || key === 'game_type') return kind === 'game' || kind === 'unknown';
  return true;
};
export function setValue(values: Values, name: string, value: ClassValue | undefined): Values {
  const next = { ...values };
  if (value === undefined) delete next[name];
  else next[name] = value;
  return next;
}

export function MediaKindField({ value, onChange, disabled, origin, effective }: {
  value: Kind | '';
  onChange: (value: Kind | '') => void;
  disabled?: boolean;
  origin?: Origin;
  effective?: Kind;
}) {
  const hint = origin ? `${kindLabel(effective)} · ${originLabel(origin)}` : undefined;
  return <Field label={t('mediathek.mediaKind')} hint={hint}>{props => <Select {...props} value={value}
    disabled={disabled} onChange={event => onChange(event.target.value as Kind | '')}>
    <option value="">{t('mediathek.inherit')}</option>
    {kinds.map(kind => <option key={kind} value={kind}>{kindLabel(kind)}</option>)}
  </Select>}</Field>;
}

export function EffectField({ definition, value, effective, origin, onChange, disabled }: {
  definition: ClassDefinition;
  value?: ClassValue;
  effective?: ClassValue;
  origin?: Origin;
  onChange: (value?: ClassValue) => void;
  disabled?: boolean;
}) {
  const name = className(definition);
  const unavailable = definition.kind === 'enum' && typeof value === 'string' && !definition.values?.[value];
  const current = withEffective(definition, effective, origin);
  return <div className="min-w-0 space-y-1">
    <ClassField definition={definition} label={name} value={unavailable ? undefined : value}
      disabled={disabled} emptyLabel={t('mediathek.inherit')} onChange={onChange} hint={current} />
    {classHelp(definition.class_key) && <p className="text-xs text-muted">{classHelp(definition.class_key)}</p>}
    {unavailable && <Notice tone="warn">{t('mediathek.missingLight', { name: value })}</Notice>}
    {value !== undefined && <Button variant="ghost" size="sm" disabled={disabled} onClick={() => onChange()} aria-label={t('mediathek.resetField', { name })}>
      {t('mediathek.reset')}
    </Button>}
  </div>;
}

function withEffective(definition: ClassDefinition, value?: ClassValue, origin?: Origin) {
  return `${classLabel(definition, value)} · ${originLabel(origin ?? 'default')}`;
}

export function ParentPicker({ catalog, children, onChoose, onClose }: {
  catalog: LibraryCatalog;
  children: Title[];
  onChoose: (row: Title) => void;
  onClose: () => void;
}) {
  const first = children[0]!;
  const [query, setQuery] = useState('');
  const [after, setAfter] = useState('');
  const q = useSearchText(query);
  const above = kindsAbove(first.media_kind);
  const across = above.length > 0 && children.every(child => child.media_kind === first.media_kind);
  const titles = useTitles(catalog, {
    q, after, scope: first.scope, media_type: first.media_type, signal_type: first.signal_type,
    app: across ? '' : first.catalog_metadata?.app_id ?? '', grouped: 'false', sort: 'title',
    ...(across ? { media_kind: [...above, 'unknown'].join(',') } : {}),
  });
  const choices = titles.data?.items.filter(row => children.every(child => compatibleParent(child, row))) ?? [];
  return <Dialog open size="lg" title={t('mediathek.chooseParent')} onOpenChange={shown => { if (!shown) onClose(); }}>
    <SearchField label={t('mediathek.search')} value={query} maxLength={1024} onChange={event => { setAfter(''); setQuery(event.target.value); }} />
    {titles.isPending || q !== query ? <Spinner /> : titles.isError ? <Notice tone="bad">{describeError(titles.error)}</Notice>
      : choices.length ? <Rows className="mt-3">{choices.map(row => <Row key={row.identity} title={nameOf(row)}
        sub={`${kindLabel(row.media_kind)} · ${appLabel(row)}`} onClick={() => onChoose(row)} />)}</Rows>
        : <p className="mt-3">{t('mediathek.noParents')}</p>}
    <Actions className="mt-3">
      {after && <Button onClick={() => setAfter('')}>{t('alpha10.catalog.first')}</Button>}
      {titles.data?.next_cursor && <Button onClick={() => setAfter(titles.data!.next_cursor!)}>{t('alpha10.catalog.next')}</Button>}
    </Actions>
  </Dialog>;
}
