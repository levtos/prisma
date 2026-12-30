import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useLocation, useNavigate, useSearchParams } from 'react-router';
import { t } from '@/i18n';
import { ApiError, describeError } from '@/lib/api';
import { formatTime } from '@/lib/format';
import { deepEqual } from '@/lib/json';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { Actions, BackLink, Card, Grid, PageHead, Section } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Input, Select } from '@/components/ui/form';
import { KeyValue, Notice, Spinner } from '@/components/ui/layout';
import { catalogKey, classWord } from '../pages/data';
import {
  appChoice, appLabel, artistOf, deviceLabel, episodeNumber, nameOf, originLabel, readTitle, rowChange, rowsRequest, useFamily, useSearchText, useTitles,
  type EditorRead, type Kind, type LibraryCatalog, type RowChange, type Title, type Values,
} from './data';
import { AppField, EffectField, matchesKind, MediaKindField, ParentPicker, setValue } from './fields';
import { useLibraryWrite } from './LibraryWrite';
import { readEdit, rememberEdit } from './editStorage';

export default function TitlePage({ catalogs }: { catalogs: LibraryCatalog[] }) {
  const [params] = useSearchParams();
  const catalogKeyFromLink = params.get('catalog');
  const catalog = catalogs.find(item => catalogKey(item) === catalogKeyFromLink) ?? (!catalogKeyFromLink ? catalogs[0] : undefined);
  const identity = params.get('identity') ?? '';
  const { state } = useLocation();
  const back = typeof state?.libraryBack === 'string' && /^\/mediathek(?:\?|$)/.test(state.libraryBack) ? state.libraryBack : '/mediathek';
  const read = useQuery({
    queryKey: ['catalog-entries', 'library-editor', catalogKeyFromLink, identity],
    enabled: !!catalog && !!identity,
    queryFn: ({ signal }) => readTitle(catalog!, identity, signal),
  });
  const backLink = <BackLink to={back}>{t('mediathek.title')}</BackLink>;
  if (catalog && identity && (read.isPending || read.isFetching && !read.isFetchedAfterMount)) return <>{backLink}<PageHead title={t('mediathek.titleField')} /><Spinner /></>;
  if (read.isError) return <>{backLink}<PageHead title={t('mediathek.titleField')} />
    <Notice tone="bad">{describeError(read.error)} <Button onClick={() => void read.refetch()}>{t('mediathek.retry')}</Button></Notice>
  </>;
  if (!catalog || !read.data?.entry || read.data.entry.tombstone) return <>{backLink}<PageHead title={t('ux.catalog.gone')} /></>;
  const entry = { ...read.data.entry, identity, catalog_id: catalog.catalog_id, definition_version: catalog.version };
  return <>{backLink}
    <TitleForm key={`${catalogKey(catalog)}:${identity}`} catalog={catalog} entry={entry} read={read.data}
      back={back} startPicker={params.get('group') === 'true'} reload={() => void read.refetch()} />
  </>;
}

type ReviewEdit = 'reviewed' | 'open';
interface Draft { name?: string; artist?: string; kind?: Kind | ''; classification?: string; values: Record<string, Values[string] | null>; parent?: { key: string; name: string; artist: string } | null; review?: ReviewEdit; app?: string; season?: string; episode?: string }

function TitleForm({ catalog, entry, read, back, startPicker, reload }: {
  catalog: LibraryCatalog; entry: Title; read: EditorRead; back: string; startPicker: boolean; reload: () => void;
}) {
  const navigate = useNavigate();
  const writer = useLibraryWrite();
  const storage = `title:${catalogKey(catalog)}:${entry.identity}`;
  const [recovered] = useState(() => readEdit<{ draft: Draft; version: number | null }>(storage));
  const [draft, setDraft] = useState<Draft>(recovered?.draft ?? { values: {} });
  const [baseVersion, setBaseVersion] = useState(recovered ? recovered.version : read.row_version ?? null);
  const [picker, setPicker] = useState(startPicker && !writer.locked);
  const [error, setError] = useState('');
  const [conflict, setConflict] = useState(false);
  const [more, setMore] = useState(false);
  const originalName = nameOf(entry);
  const nameOrigin = originLabel(read.source_name ? originalName === read.source_name ? 'source' : 'explicit' : 'unknown');
  const originalArtist = artistOf(entry);
  const name = draft.name ?? originalName;
  const artist = draft.artist ?? originalArtist;
  const nameEdited = name.trim() !== originalName;
  const artistEdited = artist.trim() !== originalArtist;
  const kindChoice = draft.kind ?? entry.media_kind_override ?? '';
  const kind = kindChoice || read.media_kind;
  const parentKey = draft.parent === undefined ? entry.master_key : draft.parent?.key ?? null;
  const classification = draft.classification ?? entry.classification ?? '';
  const values = Object.entries(draft.values).reduce(
    (next, [key, value]) => setValue(next, key, value ?? undefined), entry.class_values ?? {},
  );
  const ownApp = entry.app_override?.app_name ?? '';
  const app = draft.app ?? ownApp;
  const appEdited = app.trim() !== ownApp;
  const reportedSeason = String(entry.catalog_metadata?.media_season ?? '');
  const reportedEpisode = String(entry.catalog_metadata?.media_episode ?? '');
  const seasonText = draft.season ?? reportedSeason;
  const episodeText = draft.episode ?? reportedEpisode;
  const seasonEdited = seasonText !== reportedSeason;
  const episodeEdited = episodeText !== reportedEpisode;
  const ownReviewed = !!entry.reviewed_at;
  const reviewed = draft.review === undefined ? ownReviewed : draft.review === 'reviewed';
  const dirty = nameEdited || artistEdited || kindChoice !== (entry.media_kind_override ?? '') ||
    classification !== (entry.classification ?? '') || !deepEqual(values, entry.class_values ?? {}) ||
    parentKey !== entry.master_key || reviewed !== ownReviewed || appEdited || seasonEdited || episodeEdited;
  useEffect(() => rememberEdit(storage, dirty ? { draft, version: baseVersion } : undefined), [storage, dirty, draft, baseVersion]);
  const guard = useEditorGuard(dirty || writer.busy, () => { rememberEdit(storage); void navigate(back); }, writer.busy, () => {
    rememberEdit(storage);
    setDraft({ values: {} });
  });
  const disabled = !!writer.locked || writer.busy || catalog.lifecycle === 'retired';
  const outOfDate = baseVersion !== (read.row_version ?? null);
  const source = entry.catalog_metadata;
  const showArtist = !!artist || kind === 'music' || kind === 'music_video';
  const showNumbers = kind === 'series' || !!reportedSeason || !!reportedEpisode;
  const apps = useTitles(catalog, {}).data?.app_labels;
  // A main title stands for everything under it, as its line in the list does.
  const family = useFamily(catalog, entry.identity, { library: 'true' }, !entry.master_key);
  const whole = family.data?.entry?.variant_count ? family.data.entry : undefined;
  // A music video takes its artist from the song above it, or from the artists already known.
  const clip = kind === 'music_video';
  const above = useQuery({
    queryKey: ['catalog-entries', 'library-parent', catalogKey(catalog), entry.master_identity],
    queryFn: ({ signal }) => readTitle(catalog, entry.master_identity!, signal),
    enabled: clip && !!entry.master_identity && draft.parent === undefined,
  });
  const parentArtist = draft.parent === undefined ? above.data?.entry ? artistOf(above.data.entry) : '' : draft.parent?.artist ?? '';
  const songs = useTitles(catalog, { q: useSearchText(artist), media_kind: 'music', grouped: 'false', limit: '250' }, clip);
  const known = [...new Set((songs.data?.items ?? []).map(artistOf).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'de'));
  const parentTitle = draft.parent === undefined ? read.master_title : draft.parent?.name ?? null;
  const change: RowChange = {
    ...rowChange(entry),
    display_name: nameEdited ? name.trim() : entry.display_name ?? '',
    class_values: values,
    classification: parentKey ? null : classification || null,
    master_key: parentKey,
    ...(kindChoice !== (entry.media_kind_override ?? '') ? { media_kind_override: kindChoice || null } : {}),
    ...(artistEdited ? { display_metadata: { ...entry.display_metadata, ...(artist.trim() ? { artist: artist.trim() } : { artist: '' }) } } : {}),
    ...(reviewed !== ownReviewed ? { reviewed_at: reviewed ? new Date().toISOString() : null } : {}),
    ...(appEdited ? { app_override: appChoice(app, apps) } : {}),
    ...(seasonEdited ? { season_override: episodeNumber(seasonText) } : {}),
    ...(episodeEdited ? { episode_override: episodeNumber(episodeText) } : {}),
  };
  const submit = () => {
    setError('');
    void writer.check(catalog, {
      ...rowsRequest(catalog), changes: [change], row_versions: { [entry.identity]: baseVersion },
    }, () => { guard.finish(); }, failure => {
      if (failure instanceof ApiError && failure.kind === 'conflict') { setConflict(true); reload(); }
      setError(describeError(failure));
    });
  };
  // The preview names everything that goes; nothing is deleted before "Speichern".
  const remove = () => {
    setError('');
    void writer.check(catalog, {
      ...rowsRequest(catalog), changes: [{ ...rowChange(entry), tombstone: true, deleted: true }],
      row_versions: { [entry.identity]: baseVersion },
    }, () => { guard.finish(); void navigate(back); }, failure => setError(describeError(failure)));
  };
  const effects = (catalog.class_definitions ?? []).filter(definition => matchesKind(definition.class_key, kind));
  const privateEffect = effects.find(definition => definition.class_key === 'content');
  const facts = read.sightings ?? entry;
  const identityFacts = [
    { label: t('mediathek.device'), value: deviceLabel(entry.scope, catalog) },
    ...(source?.media_series_title && kind === 'series' ? [{ label: t('mediathek.kind.series'), value: source.media_series_title }] : []),
  ];
  const renderEffect = (definition: typeof effects[number]) => <EffectField key={definition.class_key} definition={definition}
    value={values[definition.class_key]} effective={read.effective_class_values?.[definition.class_key]} origin={read.class_origins?.[definition.class_key]}
    disabled={disabled} onChange={value => setDraft(current => ({ ...current, values: { ...current.values, [definition.class_key]: value ?? null } }))} />;
  return <>
    <PageHead title={originalName} sub={t('mediathek.afterSave')} />
    {(writer.locked || catalog.lifecycle === 'retired') && <Notice tone="warn" className="mb-4" title={t('mediathek.readOnly')}>
      {writer.locked || t('mediathek.retired')}
    </Notice>}
    {error && <Notice tone="bad" className="mb-4">{error}</Notice>}
    {(dirty && outOfDate || conflict) && <Notice tone="warn" className="mb-4" title={t('mediathek.changedSince')}>
      <Button disabled={writer.busy} onClick={() => { setBaseVersion(read.row_version ?? null); setConflict(false); setError(''); }}>{t('mediathek.compareAgain')}</Button>
    </Notice>}
    <Grid className="items-start">
      <div className="space-y-4">
        <Section title={t('mediathek.what')}>
          <Card className="space-y-4">
            <Field label={t('mediathek.titleField')} hint={nameOrigin}>
              {props => <Input {...props} disabled={disabled} value={name} maxLength={1024} onChange={event => setDraft(current => ({ ...current, name: event.target.value }))} />}
            </Field>
            {showArtist && kind !== 'game' && <Field label={t('mediathek.artist')}>
              {props => <Input {...props} disabled={disabled} value={artist} maxLength={1024} list={clip ? 'known-artists' : undefined}
                onChange={event => setDraft(current => ({ ...current, artist: event.target.value }))} />}
            </Field>}
            {clip && <datalist id="known-artists">{known.map(name => <option key={name} value={name} />)}</datalist>}
            {clip && parentArtist && parentArtist !== artist && <Button size="sm" disabled={disabled}
              onClick={() => setDraft(current => ({ ...current, artist: parentArtist }))}>{t('mediathek.parentArtist', { name: parentArtist })}</Button>}
            <MediaKindField value={kindChoice} effective={read.media_kind} origin={read.media_kind_origin} disabled={disabled}
              onChange={value => setDraft(current => ({ ...current, kind: value }))} />
            {kindChoice && <Button variant="ghost" size="sm" disabled={disabled}
              onClick={() => setDraft(current => ({ ...current, kind: '' }))}>{t('mediathek.resetKind')}</Button>}
            <AppField id="known-apps" value={app} known={apps} disabled={disabled} hint={t('mediathek.appNow', { name: appLabel(entry) })}
              onChange={value => setDraft(current => ({ ...current, app: value }))} />
            {showNumbers && <div className="grid grid-cols-2 gap-3">
              <Field label={t('mediathek.season')}>{props => <Input {...props} type="number" min={0} max={99999} disabled={disabled} value={seasonText}
                onChange={event => setDraft(current => ({ ...current, season: event.target.value }))} />}</Field>
              <Field label={t('mediathek.episode')}>{props => <Input {...props} type="number" min={0} max={99999} disabled={disabled} value={episodeText}
                onChange={event => setDraft(current => ({ ...current, episode: event.target.value }))} />}</Field>
            </div>}
            <KeyValue items={identityFacts} />
            <div className="space-y-1">
              <p>{t('mediathek.parent')} · {parentTitle || t('mediathek.independent')}</p>
              <Actions>
                <Button disabled={disabled} onClick={() => setPicker(true)}>{t('mediathek.chooseParent')}</Button>
                {parentKey && <Button disabled={disabled} onClick={() => setDraft(current => ({ ...current, parent: null }))}>{t('mediathek.detach')}</Button>}
              </Actions>
            </div>
          </Card>
        </Section>
        <Section title={t('mediathek.sightings')}>
          <Card><KeyValue items={[
            { label: t('mediathek.first'), value: formatTime(facts.first_seen ?? entry.tc_metadata?.contexts?.[0]?.telemetry?.first_seen) },
            { label: t('mediathek.latest'), value: formatTime(whole?.family_last_seen || facts.last_seen || entry.tc_metadata?.contexts?.[0]?.telemetry?.last_seen) },
            { label: t('mediathek.seenCount'), value: whole?.family_seen_count !== undefined
                ? t('mediathek.seenWithParts', { count: whole.family_seen_count }) : facts.seen_count ?? '–' },
          ]} /></Card>
        </Section>
      </div>
      <div className="space-y-4">
        <Section title={t('mediathek.effect')}>
          <Card className="space-y-4">
            {effects.filter(definition => definition !== privateEffect).map(renderEffect)}
            {privateEffect && (more || read.effective_class_values?.content === 'private' || values.content !== undefined) && renderEffect(privateEffect)}
            {privateEffect && !more && read.effective_class_values?.content !== 'private' && values.content === undefined &&
              <Button variant="ghost" onClick={() => setMore(true)}>{t('mediathek.moreDetails')}</Button>}
            {!catalog.class_definitions?.length && <Field label={t('mediathek.content')} hint={classWord(catalog, read.effective_classification)}>
              {props => <Select {...props} disabled={disabled || !!parentKey} value={classification}
                onChange={event => setDraft(current => ({ ...current, classification: event.target.value }))}>
                <option value="">{t('mediathek.inherit')}</option>
                {catalog.classification_schema.values.map(value => <option key={value} value={value}>{classWord(catalog, value)}</option>)}
              </Select>}
            </Field>}
            <Field label={t('mediathek.review')} hint={t(reviewed ? 'mediathek.reviewed' : 'mediathek.openMark')}>
              {props => <Select {...props} disabled={disabled} value={reviewed ? 'reviewed' : 'open'} onChange={event => setDraft(current => ({ ...current, review: event.target.value as ReviewEdit }))}>
                <option value="open">{t('mediathek.openMark')}</option>
                <option value="reviewed">{t('mediathek.reviewed')}</option>
              </Select>}
            </Field>
          </Card>
        </Section>
        <Actions>
          <Button variant="primary" disabled={!dirty || !name.trim() || disabled || outOfDate || conflict} onClick={submit}>{t('mediathek.check')}</Button>
          <Button disabled={writer.busy} onClick={() => guard.requestClose()}>{t('mediathek.cancel')}</Button>
          <Button variant="ghost" disabled={dirty || disabled || outOfDate || conflict} onClick={remove}>{t('mediathek.delete')}</Button>
        </Actions>
      </div>
    </Grid>
    {picker && !disabled && <ParentPicker catalog={catalog} children={[{ ...entry, media_kind: kind }]} onClose={() => setPicker(false)}
      onChoose={parent => { setDraft(current => ({ ...current, parent: { key: parent.key, name: nameOf(parent), artist: artistOf(parent) } })); setPicker(false); }} />}
    {guard.confirmation}
  </>;
}
