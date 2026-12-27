import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { Actions, BackLink, Card, Grid, Hero, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Field, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { api, describeError } from '@/lib/api';
import { refreshRevisionViews, useObjectStorage } from '@/lib/queries';
import { uuid } from '@/lib/uuid';
import type { Catalog, Entry } from '../CatalogPage';
import { catalogLabel } from '../catalogLabels';
import { ClassField, type ClassValue } from '../ClassFields';
import { titleLabel } from '../titleLabel';
import { CareConfirm } from './CareConfirm';
import { entryHref } from './CatalogHome';
import { careBody, catalogKey, classWord, dimensions, effectiveText, useCare } from './data';
import { useEntry, type EntryRead } from './useEntry';

const dayAndMonth = new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', day: 'numeric', month: 'long' });
export const catalogsHref = (catalog: Catalog | undefined) => catalog ? `/catalog-care/titles?${new URLSearchParams({ catalog: catalogKey(catalog) })}` : '/catalog-care/titles';

/** Where the class that applies comes from. */
function originText(catalog: Catalog, entry: Entry): string {
  if (entry.master_key) return t('ux.catalog.from.master');
  const own = dimensions(catalog).length ? Object.keys(entry.class_values ?? {}).length > 0 : !!entry.classification;
  return t(own ? 'ux.catalog.from.own' : 'ux.catalog.from.default');
}

export default function EntryPage() {
  const { catalog, identity, entry, read, loading, error } = useEntry();
  const back = <BackLink to={catalogsHref(catalog)}>{t('ux.sources.tab.catalogs')}</BackLink>;
  if (loading) return <>{back}<Spinner /></>;
  if (!catalog || !entry || !read) return <>{back}<PageHead title={t('ux.catalog.gone')} sub={error ? describeError(error) : t('ux.catalog.gone.text')} /></>;
  return <>
    {back}
    <PageHead title={titleLabel(entry)} sub={[catalogLabel(catalog), entry.first_seen ? t('ux.catalog.firstSeen', { day: dayAndMonth.format(Date.parse(entry.first_seen)) }) : ''].filter(Boolean).join(' · ')} />
    <EntryForm key={`${identity} ${read.content_revision}`} catalog={catalog} entry={entry} read={read} />
  </>;
}

function EntryForm({ catalog, entry, read }: { catalog: Catalog; entry: Entry; read: EntryRead }) {
  const navigate = useNavigate();
  const care = useCare();
  const named = dimensions(catalog);
  const variant = !!entry.master_key;
  const reviewed = entry.review_status === 'reviewed';
  const [role, setRole] = useState(variant ? 'variant' : 'independent');
  const [value, setValue] = useState(entry.classification ?? '');
  const [values, setValues] = useState<Record<string, ClassValue>>(entry.class_values ?? {});
  const [mark, setMark] = useState(reviewed);
  useEffect(() => { setMark(reviewed); }, [reviewed]);
  const changedKey = named.find(item => JSON.stringify(values[item.class_key]) !== JSON.stringify(entry.class_values?.[item.class_key]))?.class_key;
  const classChanged = named.length ? !!changedKey : value !== (entry.classification ?? '');
  const changed = role !== (variant ? 'variant' : 'independent') || classChanged || mark !== reviewed;
  const check = () => {
    if (role === 'variant' && !variant) return void navigate(entryHref(catalog, entry.identity, 'master'));
    const body = (action: string, extra = {}) => care.check(careBody(catalog, read.content_revision, read.active_revision, action, [entry.identity], extra));
    const own = named.length ? (changedKey ? { class_key: changedKey, class_value: values[changedKey] } : {}) : { classification: value || read.effective_classification };
    if (role === 'master') return void body('promote', named.length ? {} : { classification: value || read.effective_classification });
    if (variant && role === 'independent') return void body('ungroup', own);
    if (classChanged) return void body('classify', own);
    return void body(mark ? 'review' : 'open');
  };
  return <>
    <Grid>
      <Card className="space-y-3">
        <Hero as="h2" sub={<p>{originText(catalog, entry)}</p>}>{effectiveText(catalog, entry)}</Hero>
        <p className="ux-small">{[originText(catalog, entry) === t('ux.catalog.from.default') ? t('ux.catalog.ownMissing') : '', t(reviewed ? 'ux.catalog.reviewed' : 'ux.catalog.notReviewed')].filter(Boolean).join(' · ')}</p>
        <Field label={t('ux.catalog.role')}>{props => <Select {...props} value={role} onChange={event => setRole(event.target.value)}>
          <option value="independent">{t(entry.variant_count ? 'ux.catalog.role.master' : 'ux.catalog.role.independent')}</option>
          <option value="variant">{t('ux.catalog.variant')}</option>
          {variant && <option value="master">{t('ux.catalog.role.promote')}</option>}
        </Select>}</Field>
        {named.length ? named.map(definition => <ClassField key={definition.class_key} definition={definition} value={values[definition.class_key]} emptyLabel={t('ux.catalog.noClass')}
          disabled={variant && role !== 'independent' || !!changedKey && changedKey !== definition.class_key}
          onChange={next => setValues(current => { const copy = { ...current }; if (next === undefined) delete copy[definition.class_key]; else copy[definition.class_key] = next; return copy; })} />)
          : <Field label={t('ux.catalog.ownClass')}>{props => <Select {...props} value={value} disabled={variant && role === 'variant'} onChange={event => setValue(event.target.value)}>
            {!entry.classification && <option value="">{t('ux.catalog.noClass')}</option>}
            {catalog.classification_schema.values.map(item => <option key={item} value={item}>{classWord(catalog, item)}</option>)}
          </Select>}</Field>}
        {variant && role === 'variant' && <p className="ux-small">{t('ux.catalog.inherits')}</p>}
        <Checkbox checked={mark || classChanged} disabled={classChanged} label={t('ux.catalog.markReviewed')} onCheckedChange={next => setMark(next === true)} />
        <Actions><Button variant="primary" disabled={!changed || care.busy} disabledReason={t('ux.sources.unchanged')} onClick={check}>{t('ux.manual.check')}</Button></Actions>
      </Card>
      <Rows>
        <Row title={t('ux.catalog.changeMaster')} to={entryHref(catalog, entry.identity, 'master')} />
        <Row title={t('ux.catalog.checkVariants')} to={`/catalog-care?${new URLSearchParams({ catalog: catalogKey(catalog), view: 'all', q: entry.key })}`} />
        <RemoveEntry catalog={catalog} entry={entry} read={read} />
      </Rows>
    </Grid>
    <CareConfirm care={care} />
  </>;
}

/** Removing uses the same checked write as the full editor. */
function RemoveEntry({ catalog, entry, read }: { catalog: Catalog; entry: Entry; read: EntryRead }) {
  const rows = useObjectStorage();
  const cache = useQueryClient();
  const navigate = useNavigate();
  const [checked, setChecked] = useState<{ preview: string; keys: number; contracts: number; body: Record<string, unknown> } | null>(null);
  const [error, setError] = useState('');
  const change = () => ({ scope: entry.scope, media_type: entry.media_type, signal_type: entry.signal_type, key: entry.key, master_key: entry.master_key, note: entry.note, display_name: entry.display_name, tombstone: true,
    ...(dimensions(catalog).length ? { class_values: entry.class_values ?? {} } : { classification: entry.classification }) });
  const check = async () => {
    setError('');
    const common = { catalog_id: catalog.catalog_id, definition_version: catalog.version, reason: t('alpha10.catalog.reason'), changes: [change()] };
    try {
      if (rows) {
        const result = await api<{ preview_id: string; affected_keys: number; affected_contract_count: number }>('catalogs/rows/preview', { method: 'POST', interactive: true, body: { ...common, row_versions: { [entry.identity]: read.row_version ?? null } } });
        setChecked({ preview: result.preview_id, keys: result.affected_keys, contracts: result.affected_contract_count, body: {} });
      } else {
        const body = { ...common, expected_active_revision: read.active_revision, expected_content_revision: read.content_revision, request_id: uuid() };
        const result = await api<{ affected_keys: number; affected_contracts: number }>('catalogs/preview', { method: 'POST', interactive: true, body });
        setChecked({ preview: '', keys: result.affected_keys, contracts: result.affected_contracts, body });
      }
    } catch (failure) { setError(describeError(failure)); }
  };
  const remove = async () => {
    if (!checked) return;
    try {
      if (checked.preview) await api('catalogs/rows/save', { method: 'POST', interactive: true, body: { preview_id: checked.preview, request_id: uuid() } });
      else await api('catalogs/entries', { method: 'POST', interactive: true, body: checked.body });
      await refreshRevisionViews(cache, 'catalog');
      void navigate(catalogsHref(catalog));
    } catch (failure) { setError(describeError(failure)); }
    finally { setChecked(null); }
  };
  return <>
    <Row title={t('ux.catalog.remove')} onClick={() => void check()} />
    {error && <div className="ux-row"><Notice tone="bad">{error}</Notice></div>}
    <ConfirmDialog open={!!checked} onOpenChange={open => !open && setChecked(null)} title={t('ux.catalog.remove.ask', { name: titleLabel(entry) })}
      description={checked ? t('ux.catalog.save.effect', { entries: checked.keys, contracts: checked.contracts }) : ''} confirmLabel={t('ux.sources.remove.confirm')} onConfirm={() => void remove()} />
  </>;
}
