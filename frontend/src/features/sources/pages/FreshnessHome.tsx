import { useState } from 'react';
import { CircleHelp, Radio } from 'lucide-react';
import { useNavigate } from 'react-router';
import { Actions, Card, Grid, Hero, Row, Rows, Section } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { t } from '@/i18n';
import { SourcesHead } from './SourcesHead';
import { kindGroups, ruleDuration, singleRulePath, sharedRulePath, type KindGroup } from './freshnessModel';
import { useSources } from './useSources';

export const groupLine = (group: KindGroup) => [
  t(group.sources.length === 1 ? 'b4.sourceOne' : 'b4.sourceCount', { count: group.sources.length }),
  !group.template ? t(group.sources.length === 1 ? 'ux.freshness.ownOne' : 'ux.freshness.allOwn') : group.own.length ? t(group.own.length === 1 ? 'ux.freshness.oneException' : 'ux.freshness.exceptions', { count: group.own.length }) : null,
].filter(Boolean).join(' · ');

/** "Wie lange gilt eine Meldung?" – kinds first, the chosen one's time beside them. */
export default function FreshnessHome() {
  const { config, loading, items } = useSources();
  const navigate = useNavigate();
  const groups = kindGroups(config, items);
  const open = items.filter(item => item.openKind);
  const [chosen, setChosen] = useState('');
  const [picking, setPicking] = useState(false);
  const group = groups.find(entry => entry.key === chosen) ?? groups[0];
  const single = () => {
    if (!group) return;
    if (group.sources.length === 1) void navigate(singleRulePath(group.sources[0]!.id));
    else setPicking(true);
  };
  return <>
    <SourcesHead current="freshness" />
    <ReadOnlyNotice what={t('features.sources.SourcesPage.sources_bindings_613cff')} />
    {loading && <Spinner />}
    {!loading && <Grid>
      <Section title={t('ux.freshness.which')}>
        <Rows>
          {groups.map(entry => <Row key={entry.key} icon={Radio} title={entry.title} sub={groupLine(entry)} selected={entry.key === group?.key} onClick={() => setChosen(entry.key)} />)}
          {open.length > 0 && <Row icon={CircleHelp} title={t('ux.sources.kind.open')} sub={t(open.length === 1 ? 'b4.sourceOne' : 'b4.sourceCount', { count: open.length })} to="/sources/freshness/kind" />}
          <Row title={t('ux.freshness.share')} to="/sources/freshness/share" />
          <Row title={t('ux.freshness.all')} sub={t('ux.freshness.all.sub')} to="/sources/freshness/all" />
        </Rows>
      </Section>
      {group && <Card className="space-y-3 self-start">
        <Hero sub={<p>{t('ux.freshness.holds', { name: group.name })}</p>}>{ruleDuration(group.rule)}</Hero>
        <p className="ux-small">{t('ux.freshness.asking')}</p>
        <Actions>
          <Button onClick={single}>{t('ux.freshness.onlyHere')}</Button>
          <Button onClick={() => void navigate(sharedRulePath(group))}>{t('ux.freshness.forAll')}</Button>
        </Actions>
      </Card>}
    </Grid>}
    <Dialog open={picking} onOpenChange={setPicking} title={t('ux.freshness.which.source')}>
      <Rows>{group?.sources.map(item => <Row key={item.id} title={item.name} sub={item.room} to={singleRulePath(item.id)} />)}</Rows>
    </Dialog>
  </>;
}
