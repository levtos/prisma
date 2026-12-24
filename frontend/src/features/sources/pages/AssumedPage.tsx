import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { Actions, BackLink, Card, Grid, PageHead, Row, Rows, Section } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox, Switch } from '@/components/ui/controls';
import { Spinner } from '@/components/ui/layout';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { t } from '@/i18n';
import { deepEqual } from '@/lib/json';
import { acceptAssumed, acceptsAssumed, sameDevice } from './assumed';
import { useSources } from './useSources';

/** "Vermutete Werte": one decision for one source, on request for its whole device. */
export default function AssumedPage() {
  const { sourceId = '' } = useParams();
  const { config, loading, items } = useSources();
  const navigate = useNavigate();
  const [choice, setChoice] = useState<boolean | null>(null);
  const [all, setAll] = useState(false);
  const [checking, setChecking] = useState(false);
  const item = items.find(entry => entry.id === sourceId);
  const back = <BackLink to={sourceHref(sourceId)}>{item?.name ?? t('ux.sources.tab.mine')}</BackLink>;
  if (loading) return <>{back}<Spinner /></>;
  if (!config || !item?.entityId || item.calendar) return <>{back}<PageHead title={t('ux.sources.gone')} sub={t('ux.sources.gone.text')} /></>;
  const stored = acceptsAssumed(config, sourceId);
  const accept = choice ?? stored;
  const others = sameDevice(items, item);
  const names = others.map(entry => entry.name).join(', ');
  const next = acceptAssumed(config, [sourceId, ...(all ? others.map(entry => entry.id) : [])], accept);
  const unchanged = deepEqual(next, config);
  const leave = () => void navigate(sourceHref(sourceId));
  const summary = t(accept ? 'ux.assumed.summary.on' : 'ux.assumed.summary.off', { names: [item.name, ...(all ? others.map(entry => entry.name) : [])].join(', ') });
  return <>
    {back}
    <PageHead title={t('ux.assumed.title')} sub={t('ux.assumed.sub', { name: item.name })} />
    <ReadOnlyNotice what={t('features.sources.SourcesPage.sources_bindings_613cff')} />
    <Grid>
      <Card className="space-y-3">
        <p>{t('ux.assumed.what')}</p>
        <Switch label={t('ux.assumed.accept')} checked={accept} onCheckedChange={setChoice} />
        <p className="ux-small" role="status">{t(accept ? 'ux.assumed.on' : 'ux.assumed.off')}</p>
        {others.length > 0 && <Checkbox checked={all} onCheckedChange={setAll} label={t('ux.assumed.all', { names })} />}
        <Actions>
          <Button onClick={leave}>{t('common.cancel')}</Button>
          <Button variant="primary" disabled={unchanged} disabledReason={t('ux.sources.unchanged')} onClick={() => setChecking(true)}>{t('ux.manual.check')}</Button>
        </Actions>
      </Card>
      <Section title={t('ux.assumed.know')}>
        <Rows>
          <Row title={t('ux.assumed.know.when')} sub={t('ux.assumed.know.when.sub')} />
          <Row title={t('ux.assumed.know.trace')} sub={t('ux.assumed.know.trace.sub')} />
        </Rows>
      </Section>
    </Grid>
    {checking && <DraftEditor base={config} input={next} dirty={!unchanged} title={t('ux.assumed.title')} plan={() => ({ config: next })} onClose={() => setChecking(false)} onSaved={leave}><p>{summary}</p></DraftEditor>}
  </>;
}
