import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useNavigate, useSearchParams } from 'react-router';
import { t } from '@/i18n';
import { ApiError, describeError } from '@/lib/api';
import { deepEqual } from '@/lib/json';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { Actions, BackLink, ButtonLink, Card, Grid, PageHead, Row, Rows, Section } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice, Spinner } from '@/components/ui/layout';
import { catalogKey } from '../pages/data';
import { deviceLabel, owners, rowsRequest, titleOwner, useTitles, type LibraryCatalog, type ScopeCount, type Values } from './data';
import { EffectField, setValue } from './fields';
import { useLibraryWrite } from './LibraryWrite';
import { readEdit, rememberEdit } from './editStorage';

const deviceKey = (row: ScopeCount) => `${titleOwner(row)}:${row.scope}`;
const appKey = (row: ScopeCount) => `${deviceKey(row)}:${row.app ?? ''}`;
const targetHref = (row: ScopeCount) => `/mediathek/vorgaben?${new URLSearchParams({
  catalog: titleOwner(row), scope: row.scope, ...(row.app ? { app: row.app } : {}),
})}`;
const names = new Intl.NumberFormat('de-DE');

function scopeTargets(catalogs: LibraryCatalog[], observed: ScopeCount[]) {
  const devices = new Map<string, ScopeCount>();
  const apps = new Map<string, ScopeCount>();
  for (const row of observed) {
    const key = deviceKey(row);
    devices.set(key, { ...row, count: row.count + (devices.get(key)?.count ?? 0), app: null, app_name: null });
    if (row.app) apps.set(appKey(row), row);
  }
  for (const catalog of catalogs) {
    const preferences = catalog.scope_defaults ?? {};
    const scopes = new Set([...Object.keys(preferences), ...(catalog.device_scope ? [catalog.device_scope] : [])]);
    for (const scope of scopes) {
      const row = { catalog_id: catalog.catalog_id, definition_version: catalog.version, scope, app: null, app_name: null, count: 0 };
      if (!devices.has(deviceKey(row))) devices.set(deviceKey(row), row);
      for (const app of Object.keys(preferences[scope]?.apps ?? {})) {
        const target = { ...row, app };
        if (!apps.has(appKey(target))) apps.set(appKey(target), target);
      }
    }
  }
  return { devices: [...devices.values()], apps: [...apps.values()] };
}

export function AppsPage({ catalogs }: { catalogs: LibraryCatalog[] }) {
  const page = useTitles(undefined, { limit: '1' });
  const targets = scopeTargets(catalogs, page.data?.title_scopes ?? []);
  const byKey = owners(catalogs);
  const title = (row: ScopeCount) => deviceLabel(row.scope, byKey.get(titleOwner(row)));
  const appTitle = (row: ScopeCount) => row.app_name || t('mediathek.noApp');
  const appOrder = (a: ScopeCount, b: ScopeCount) => appTitle(a).localeCompare(appTitle(b), 'de') || title(a).localeCompare(title(b), 'de');
  const deviceOrder = (a: ScopeCount, b: ScopeCount) => title(a).localeCompare(title(b), 'de');
  const summary = (row: ScopeCount) => {
    const values = byKey.get(titleOwner(row))?.scope_defaults?.[row.scope];
    const count = Object.keys(row.app ? values?.apps?.[row.app] ?? {} : values?.device ?? {}).length;
    return `${t('mediathek.titleCount', { count: names.format(row.count) })} · ${t('mediathek.preferenceCount', { count })}`;
  };
  return <>
    <BackLink to="/mediathek">{t('mediathek.title')}</BackLink>
    <PageHead title={t('mediathek.appsDevices')} sub={t('mediathek.appsSub')} />
    {page.isPending ? <Spinner /> : page.isError ? <Notice tone="bad">{describeError(page.error)} <Button onClick={() => void page.refetch()}>{t('mediathek.retry')}</Button></Notice>
      : <Grid className="items-start">
        <Section title={t('mediathek.apps')}>
          {targets.apps.length ? <Rows>{targets.apps.sort(appOrder).map(row => <Row key={appKey(row)} title={appTitle(row)}
            sub={`${title(row)} · ${summary(row)}`} to={targetHref(row)} />)}</Rows> : <Card>{t('mediathek.noApps')}</Card>}
        </Section>
        <Section title={t('mediathek.devices')}>
          {targets.devices.length ? <Rows>{targets.devices.sort(deviceOrder).map(row => <Row key={deviceKey(row)} title={title(row)}
            sub={summary(row)} to={targetHref(row)} />)}</Rows> : <Card>{t('mediathek.noDevices')}</Card>}
        </Section>
      </Grid>}
  </>;
}

export function PreferencesPage({ catalogs }: { catalogs: LibraryCatalog[] }) {
  const [params] = useSearchParams();
  const catalog = catalogs.find(item => catalogKey(item) === params.get('catalog'));
  const scope = params.get('scope') ?? '';
  const app = params.get('app') ?? '';
  const page = useTitles(catalog, { limit: '1' }, !!catalog);
  const back = <BackLink to="/mediathek/apps">{t('mediathek.appsDevices')}</BackLink>;
  if (!catalog || !scope) return <>{back}<PageHead title={t('mediathek.noDevices')} /></>;
  const targets = scopeTargets([catalog], page.data?.title_scopes ?? []);
  const target = (app ? targets.apps : targets.devices).find(row => row.scope === scope && (row.app ?? '') === app);
  if (page.isPending) return <>{back}<PageHead title={t('mediathek.preferences')} /><Spinner /></>;
  if (page.isError) return <>{back}<PageHead title={t('mediathek.preferences')} /><Notice tone="bad">{describeError(page.error)}
    <Button onClick={() => void page.refetch()}>{t('mediathek.retry')}</Button></Notice></>;
  if (!target) return <>{back}<PageHead title={t('mediathek.unknownScope')} /></>;
  const name = app ? target.app_name || t('mediathek.noApp') : deviceLabel(scope, catalog);
  return <>{back}<PreferencesForm key={appKey(target)} catalog={catalog} scope={scope} app={app} name={name} count={target.count} /></>;
}

function PreferencesForm({ catalog, scope, app, name, count }: {
  catalog: LibraryCatalog; scope: string; app: string; name: string; count: number;
}) {
  const navigate = useNavigate();
  const cache = useQueryClient();
  const writer = useLibraryWrite();
  const preferences = catalog.scope_defaults?.[scope];
  const current = (app ? preferences?.apps?.[app] : preferences?.device) ?? {};
  const storage = `scope:${JSON.stringify([catalogKey(catalog), scope, app])}`;
  type Edits = Record<string, Values[string] | null>;
  const [recovered] = useState(() => readEdit<{ base: Values; edits: Edits }>(storage));
  const [base, setBase] = useState<Values>(recovered?.base ?? current);
  const [edits, setEdits] = useState<Edits>(recovered?.edits ?? {});
  const [error, setError] = useState('');
  const values = Object.entries(edits).reduce((next, [key, value]) => setValue(next, key, value ?? undefined), base);
  const dirty = !deepEqual(values, base);
  const changedSince = !deepEqual(current, base);
  useEffect(() => rememberEdit(storage, dirty ? { base, edits } : undefined), [storage, dirty, base, edits]);
  const close = () => { rememberEdit(storage); void navigate('/mediathek/apps'); };
  const guard = useEditorGuard(dirty || writer.busy, close, writer.busy, () => { rememberEdit(storage); setEdits({}); });
  const disabled = writer.busy || !!writer.locked || catalog.lifecycle === 'retired';
  const definitions = catalog.class_definitions ?? [];
  const submit = () => {
    setError('');
    void writer.check(catalog, {
      ...rowsRequest(catalog), defaults: [{ scope, ...(app ? { app } : {}), class_values: values, expected_class_values: base }],
    }, () => guard.finish(), failure => {
      if (failure instanceof ApiError && failure.kind === 'conflict') void cache.invalidateQueries({ queryKey: ['managed-catalogs'] });
      setError(describeError(failure));
    });
  };
  return <>
    <PageHead title={name} sub={t(app ? 'mediathek.appPreferences' : 'mediathek.devicePreferences')} />
    {writer.locked && <Notice tone="warn" className="mb-4">{writer.locked}</Notice>}
    {error && <Notice tone="bad" className="mb-4">{error}</Notice>}
    {changedSince && <Notice tone="warn" className="mb-4" title={t('mediathek.changedSince')}>
      <Button onClick={() => { setBase(current); setError(''); }}>{t('mediathek.compareAgain')}</Button>
    </Notice>}
    <Grid className="items-start">
      <Section title={t('mediathek.preferences')}>
        <Card className="space-y-4">
          {definitions.length ? definitions.map(definition => {
            const own = values[definition.class_key];
            const device = app ? preferences?.device?.[definition.class_key] : undefined;
            const validDevice = typeof device === 'string' && definition.kind === 'enum' && !definition.values?.[device] ? undefined : device;
            const validOwn = typeof own === 'string' && definition.kind === 'enum' && !definition.values?.[own] ? undefined : own;
            return <EffectField key={definition.class_key} definition={definition} value={own}
              effective={validOwn ?? validDevice ?? definition.default}
              origin={validOwn !== undefined ? 'explicit' : validDevice !== undefined ? 'device' : 'default'}
              onChange={value => setEdits(previous => ({ ...previous, [definition.class_key]: value ?? null }))} disabled={disabled} />;
          }) : <p>{t('mediathek.noPreferences')}</p>}
          <Actions>
            <Button variant="primary" disabled={!dirty || disabled || changedSince} onClick={submit}>{t('mediathek.check')}</Button>
            <Button disabled={writer.busy} onClick={() => guard.requestClose()}>{t('mediathek.cancel')}</Button>
          </Actions>
        </Card>
      </Section>
      <Section title={t('mediathek.affected', { count })}>
        <Card className="space-y-3">
          <p>{t('mediathek.defaultsHelp')}</p>
          <ButtonLink to={`/mediathek?${new URLSearchParams({ catalog: catalogKey(catalog), scope, app })}`}>{t('mediathek.showTitles')}</ButtonLink>
        </Card>
      </Section>
    </Grid>
    {guard.confirmation}
  </>;
}
