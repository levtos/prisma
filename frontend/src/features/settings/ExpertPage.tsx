import { ArrowLeftRight, Copy, History, KeyRound, ListChecks, Network, Search, Settings, type LucideIcon } from 'lucide-react';
import { BackLink, Grid, PageHead, Row, Rows, Section } from '@/components/ui/blocks';
import { t } from '@/i18n';
import { EXPERT_TOOLS } from '@/lib/navigation';

/** The extensions page stands on the settings start page as "Werkzeuge". */
const GROUPS: [string, [string, LucideIcon][]][] = [
  ['understand', [['templates', Copy], ['relations', Network], ['diagnostics', Search], ['log', History]]],
  ['care', [['transfer', ArrowLeftRight], ['catalog-care', ListChecks], ['operations', Settings], ['access', KeyRound]]],
];

/** Rarely needed tools in one place. "Expertenbereich" grants no extra rights (UX §10). */
export default function ExpertPage() {
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('expert.title')} sub={t('expert.intro')} />
    <Grid>
      {GROUPS.map(([group, tools]) => <Section key={group} title={t(`expert.group.${group}`)}>
        <Rows>
          {tools.map(([id, icon]) => {
            const tool = EXPERT_TOOLS.find(entry => entry.id === id)!;
            return <Row key={id} icon={icon} title={tool.label} sub={tool.description} to={tool.to} />;
          })}
        </Rows>
      </Section>)}
    </Grid>
    <p className="ux-small mt-4">{t('expert.noRights')}</p>
  </>;
}
