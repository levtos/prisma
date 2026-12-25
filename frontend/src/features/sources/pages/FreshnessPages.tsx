import { useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { Actions, BackLink, Card, Grid, PageHead, Row, Rows, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Input, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { asArray, asObject, str } from '@/features/authoring/model';
import { t } from '@/i18n';
import { api } from '@/lib/api';
import { deepEqual, isObject, type JsonObject } from '@/lib/json';
import type { Registry } from '@/lib/types';
import { useSave } from '@/features/authoring/useSave';
import { effectiveRule, ownRule, sensorTypeName, upgradeFreshness } from '../freshness';
import { confirmSensorTypes, shareIdenticalRule, useProposals } from '../SensorTypes';
import { ruleDuration } from './freshnessModel';
import { RefreshAsking } from './RefreshAsking';
import { useSources } from './useSources';

const BACK = '/sources/freshness';

function Head({ title, sub }: { title: string; sub: ReactNode }) {
  return <>
    <BackLink to={BACK}>{t('ux.sources.tab.freshness')}</BackLink>
    <PageHead title={title} sub={sub} />
    <ReadOnlyNotice what={t('features.sources.SourcesPage.sources_bindings_613cff')} />
  </>;
}

interface Change { config: Registry; title: string; summary: string }

/** Every change goes through the same check-and-save editor as elsewhere. */
function Check({ base, change, onClose }: { base: Registry; change: Change; onClose: () => void }) {
  const navigate = useNavigate();
  return <DraftEditor base={base} input={change.config} dirty={!deepEqual(change.config, base)} title={change.title}
    plan={() => ({ config: change.config })} onClose={onClose} onSaved={() => void navigate(BACK)}>
    <p>{change.summary}</p>
  </DraftEditor>;
}

/** The time a report stays valid, in words and minutes. */
function RuleForm({ rule, onCancel, onCheck }: { rule: JsonObject; onCancel: () => void; onCheck: (rule: JsonObject) => void }) {
  const [mode, setMode] = useState(str(rule.mode));
  const [minutes, setMinutes] = useState(rule.interval_s == null ? '' : String(Number(rule.interval_s) / 60));
  const bounded = !!mode && mode !== 'event_stateful';
  const next: JsonObject = { ...rule, mode, future_tolerance_s: rule.future_tolerance_s ?? 1 };
  if (bounded) next.interval_s = Number(minutes) * 60; else delete next.interval_s;
  if (!next.liveness_source) delete next.liveness_source;
  const valid = !!mode && (!bounded || Number(minutes) > 0);
  const changed = mode !== str(rule.mode) || (bounded && Number(minutes) * 60 !== Number(rule.interval_s));
  return <Card className="space-y-3">
    <Field label={t('ux.freshness.how')}>{props => <Select {...props} value={mode} onChange={event => setMode(event.target.value)}>
      {!mode && <option value="">{t('b4.choose')}</option>}
      <option value="event_stateful">{t('ux.freshness.mode.next')}</option>
      <option value="periodic_ttl">{t('ux.freshness.mode.time')}</option>
      <option value="report_heartbeat">{t('ux.freshness.mode.alive')}</option>
      {rule.mode === 'liveness_source' && <option value="liveness_source">{t('ux.freshness.mode.other')}</option>}
    </Select>}</Field>
    {bounded && <Field label={t('ux.freshness.minutes')}>{props => <Input {...props} type="number" min="0" step="any" inputMode="decimal" value={minutes} onChange={event => setMinutes(event.target.value)} />}</Field>}
    <Actions>
      <Button onClick={onCancel}>{t('common.cancel')}</Button>
      <Button variant="primary" disabled={!valid || !changed} disabledReason={t('ux.sources.unchanged')} onClick={() => onCheck(next)}>{t('ux.manual.check')}</Button>
    </Actions>
  </Card>;
}

function After({ extra, asking }: { extra?: ReactNode; asking: ReactNode }) {
  return <Stack>
    <Section title={t('ux.freshness.after')}>
      <Rows>
        <Row title={t('ux.freshness.after.old')} sub={t('ux.freshness.asking')} />
        {extra}
      </Rows>
    </Section>
    {asking}
  </Stack>;
}

/** "Gemeinsame Frist": one time for every source that uses it; exceptions stay. */
export function SharedRulePage() {
  const { templateId = '' } = useParams();
  const { config, loading, items } = useSources();
  const navigate = useNavigate();
  const [change, setChange] = useState<Change | null>(null);
  const template = asArray(config?.freshness_templates).filter(isObject).find(row => row.template_id === templateId);
  const sources = asArray(config?.sources).filter(isObject);
  const named = (pick: (row: JsonObject) => boolean) => sources.filter(pick).map(row => items.find(item => item.id === row.source_id)?.name).filter(Boolean).join(', ');
  const using = named(row => { const selection = asObject(row.freshness_selection); return selection.kind === 'shared' && selection.template_id === templateId; });
  const kept = named(row => asObject(row.freshness_selection).comparison_template_id === templateId);
  if (loading) return <><Head title={t('ux.freshness.shared.title')} sub={null} /><Spinner /></>;
  if (!config || !template) return <Head title={t('ux.freshness.gone')} sub={t('ux.sources.gone.text')} />;
  const save = (rule: JsonObject) => {
    const next = upgradeFreshness(config);
    const clean = { ...rule }; delete clean.liveness_source;
    next.freshness_templates = asArray(next.freshness_templates).filter(isObject).map(row => row.template_id === templateId ? { ...row, rule: clean } : row);
    setChange({ config: next, title: t('ux.freshness.shared.title'), summary: using ? t('ux.freshness.shared.summary', { names: using }) : t('ux.freshness.shared.unused') });
  };
  return <>
    <Head title={t('ux.freshness.shared.title')} sub={[using || t('ux.freshness.shared.unused'), kept && t('ux.freshness.shared.kept', { names: kept })].filter(Boolean).join(' · ')} />
    <Grid>
      <RuleForm rule={asObject(template.rule)} onCancel={() => void navigate(BACK)} onCheck={save} />
      <After asking={<RefreshAsking config={config} items={items} sourceIds={sources.filter(row => asObject(row.freshness_selection).template_id === templateId).map(row => str(row.source_id))} />}
        extra={<Row title={t('ux.freshness.viewSources')} sub={t('ux.freshness.viewSources.sub')} to={`/sources/devices?freshness=${encodeURIComponent(templateId)}`} />} />
    </Grid>
    {change && <Check base={config} change={change} onClose={() => setChange(null)} />}
  </>;
}

/** An own time for exactly one source. */
export function SourceRulePage() {
  const { sourceId = '' } = useParams();
  const { config, loading, items } = useSources();
  const navigate = useNavigate();
  const [change, setChange] = useState<Change | null>(null);
  const item = items.find(entry => entry.id === sourceId);
  const source = asArray(config?.sources).filter(isObject).find(row => row.source_id === sourceId);
  if (loading) return <><Head title={t('ux.freshness.single.title')} sub={null} /><Spinner /></>;
  if (!config || !source || !item || item.manual || item.calendar) return <Head title={t('ux.sources.gone')} sub={t('ux.sources.gone.text')} />;
  const rule = effectiveRule(config, source);
  const save = (next: JsonObject) => {
    const sources = asArray(config.sources).map(row => isObject(row) && row.source_id === sourceId ? ownRule(row, next) : row);
    setChange({ config: { ...config, sources } as Registry, title: t('ux.freshness.single.title'), summary: t('ux.freshness.single.summary', { name: item.name }) });
  };
  return <>
    <Head title={t('ux.freshness.single.name', { name: item.name })} sub={t('ux.freshness.single.sub')} />
    <Grid>
      <RuleForm key={JSON.stringify(rule)} rule={rule} onCancel={() => void navigate(BACK)} onCheck={save} />
      <After asking={<RefreshAsking config={config} items={items} sourceIds={[sourceId]} />}
        extra={<Row title={t('ux.sources.toSource')} to={`/sources/devices?source_id=${encodeURIComponent(sourceId)}`} />} />
    </Grid>
    {change && <Check base={config} change={change} onClose={() => setChange(null)} />}
  </>;
}

/** "Art bestätigen": every proposal at once, each one can be changed before it is saved. */
export function KindPage() {
  const { config, loading, items } = useSources(); const navigate = useNavigate(); const [params, setParams] = useSearchParams();
  const [choices, setChoices] = useState<Record<string, string>>({});
  const { review, dialog } = useSave(() => { setChoices({}); if (only || !undecided) void navigate(BACK); });
  const open = items.filter(item => item.openKind);
  const only = open.find(item => item.id === params.get('source')); const shown = only ? [only] : open;
  const proposals = useProposals(config ?? {}, !!config && open.length > 0);
  const head = <Head title={t('ux.freshness.kind.title')} sub={t('ux.freshness.kind.sub')} />;
  const proposed = (id: string) => proposals.data?.proposals[id]?.sensor_kind ?? ''; const chosen = (id: string) => choices[id] ?? proposed(id);
  const undecided = shown.filter(item => !chosen(item.id)).length;
  if (loading || open.length > 0 && proposals.isPending) return <>{head}<Spinner /></>;
  if (!config || !open.length) return <>{head}{dialog}<Card><p>{t('ux.freshness.kind.none')}</p></Card></>;
  const kinds = proposals.data?.sensor_kinds ?? []; const name = (kind: string) => kinds.find(row => row.sensor_kind === kind)?.display_name ?? sensorTypeName(config, kind);
  const taken = shown.filter(item => chosen(item.id)); const suggested = shown.filter(item => proposed(item.id));
  const save = () => {
    const next = confirmSensorTypes(config, kinds, Object.fromEntries(taken.map(item => [item.id, chosen(item.id)])));
    const counts = new Map<string, string[]>(); for (const item of taken) counts.set(chosen(item.id), [...counts.get(chosen(item.id)) ?? [], item.name]);
    review({ base: config, config: next, lines: [...counts].map(([kind, names]) => ({ label: name(kind), text: names.join(', ') })), title: t('ux.freshness.kind.title') });
  };
  const list = (title: string, rows: typeof shown) => rows.length > 0 && <Section title={title}><Card className="grid gap-4">{rows.map(item =>
    <Field key={item.id} label={item.name} hint={item.room}>{props => <Select {...props} value={chosen(item.id)} onChange={event => setChoices({ ...choices, [item.id]: event.target.value })}>
      <option value="">{t('ux.freshness.kind.skip')}</option>
      {kinds.map(kind => <option key={kind.sensor_kind} value={kind.sensor_kind}>{kind.display_name}</option>)}
    </Select>}</Field>)}</Card></Section>;
  return <>
    {head}
    {proposals.isError ? <Card><p role="alert" className="text-warn">{t('b31.sensor.proposalsError')}</p><Actions><Button onClick={() => void proposals.refetch()}>{t('b31.sensor.retry')}</Button></Actions></Card> : <Stack>
      <Card className="space-y-3">
        <p>{t(suggested.length ? shown.length === 1 ? 'ux.freshness.kind.haveOne' : 'ux.freshness.kind.have' : 'ux.freshness.kind.haveNone', { count: suggested.length, all: shown.length })}</p>
        <Actions><Button variant="primary" disabled={!taken.length} disabledReason={t('ux.freshness.kind.choose')} onClick={save}>{t(taken.length === 1 ? 'ux.freshness.kind.takeOne' : 'ux.freshness.kind.take', { count: taken.length })}</Button>
          {only && open.length > 1 && <Button onClick={() => setParams({})}>{t('ux.freshness.kind.all', { count: open.length })}</Button>}</Actions>
      </Card>
      {list(t('ux.freshness.kind.without'), shown.filter(item => !proposed(item.id)))}
      {list(t('ux.freshness.kind.proposals'), suggested)}
    </Stack>}
    {dialog}
  </>;
}

interface IdenticalGroup { sensor_kind: string; rule: JsonObject; sources: Record<string, { liveness_source?: string }> }

/** "Gleiche Regeln verbinden": sources with the same own time get one shared time. */
export function SharePage() {
  const { config, loading, items } = useSources();
  const navigate = useNavigate();
  const [index, setIndex] = useState(0);
  const [name, setName] = useState<string | null>(null);
  const [change, setChange] = useState<Change | null>(null);
  const found = useQuery({
    queryKey: ['freshness', config, 'identical'],
    queryFn: () => api<{ identical_own_rules: IdenticalGroup[] }>('registry/freshness', { method: 'POST', body: config!, workIntent: 'background' }),
    enabled: !!config, retry: false,
  });
  const groups = found.data?.identical_own_rules ?? [];
  const group = groups[index];
  const names = group ? Object.keys(group.sources).map(id => items.find(item => item.id === id)?.name ?? t('ux.need.aSource')).join(', ') : '';
  const suggested = group && config ? sensorTypeName(config, group.sensor_kind) : '';
  const head = <Head title={t('ux.freshness.share')} sub={t('ux.freshness.share.sub')} />;
  if (loading || (config && found.isPending)) return <>{head}<Spinner /></>;
  if (found.isError) return <>{head}<p role="alert" className="text-warn">{t('b31.sensor.proposalsError')} <Button onClick={() => void found.refetch()}>{t('b31.sensor.retry')}</Button></p></>;
  if (!config || !group) return <>{head}<Card><p>{t('ux.freshness.share.none')}</p></Card></>;
  const label = (entry: IdenticalGroup) => `${sensorTypeName(config, entry.sensor_kind)} · ${t('b31.sensor.count', { count: Object.keys(entry.sources).length })}`;
  return <>
    <Head title={t('ux.freshness.share')} sub={t('ux.freshness.share.same', { names, time: ruleDuration(group.rule) })} />
    <Grid>
    <Card className="space-y-3">
      {groups.length > 1 && <Field label={t('ux.freshness.share.which')}>{props => <Select {...props} value={index} onChange={event => { setIndex(Number(event.target.value)); setName(null); }}>
        {groups.map((entry, position) => <option key={position} value={position}>{label(entry)}</option>)}
      </Select>}</Field>}
      <p>{t('ux.freshness.share.names', { names })}</p>
      <Field label={t('ux.freshness.share.name')}>{props => <Input {...props} maxLength={256} value={name ?? suggested} onChange={event => setName(event.target.value)} />}</Field>
      <Actions>
        <Button onClick={() => void navigate(BACK)}>{t('common.cancel')}</Button>
        <Button variant="primary" disabled={!(name ?? suggested).trim()} onClick={() => setChange({ config: shareIdenticalRule(config, group, name ?? suggested), title: t('ux.freshness.share'), summary: t('ux.freshness.share.names', { names }) })}>{t('ux.manual.check')}</Button>
      </Actions>
    </Card>
    <RefreshAsking config={config} items={items} sourceIds={Object.keys(group.sources)} />
    </Grid>
    {change && <Check base={config} change={change} onClose={() => setChange(null)} />}
  </>;
}
