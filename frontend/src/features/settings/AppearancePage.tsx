import { useNavigate } from 'react-router';
import { Actions, BackLink, Card, Grid, Hero, PageHead, Pill, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Field, Select } from '@/components/ui/form';
import { clockOf } from '@/features/dayphase/model';
import { phaseName } from '@/features/dayphase/names';
import { useToday } from '@/features/dayphase/useDay';
import { t } from '@/i18n';
import { setAppearance, useAppearance, type Mode, type Palette } from '@/lib/appearance';

const MODES: Mode[] = ['system', 'light', 'dark'];
const PALETTES: Palette[] = ['poppy', 'graphit'];

/** Shows the chosen colours on today's real answer; the warning is named as a sample. */
function Preview() {
  const { plan, phase, index } = useToday();
  const navigate = useNavigate();
  const next = plan && index !== undefined ? plan.phases[index + 1] : undefined;
  return <Section title={t('ux.look.preview')}>
    <Card>
      <Hero sub={next ? t('ux.look.next', { time: clockOf(next.start), phase: phaseName(next.phase) }) : t('ux.look.sample')}>{phase ? phaseName(phase) : t('ux.look.answer')}</Hero>
      <p className="text-warn">{t('ux.look.warning')}</p>
      <div><Button variant="primary" onClick={() => void navigate('/settings')}>{t('ux.look.done')}</Button></div>
    </Card>
  </Section>;
}

/** Display choices live only in this browser (Kaleido kit rules): no server round trip. */
export default function AppearancePage() {
  const appearance = useAppearance();
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('ux.look.title')} sub={t('ux.look.hint')} />
    <Grid>
      <Stack>
        <Card>
          <Field label={t('ux.look.colours')}>{props => <Select {...props} value={appearance.palette} onChange={event => setAppearance({ palette: event.target.value as Palette })}>{PALETTES.map(palette => <option key={palette} value={palette}>{t(`appearance.palette.${palette}`)}</option>)}</Select>}</Field>
          <Actions><div role="group" aria-label={t('appearance.mode')} className="ux-actions">{MODES.map(mode => <Pill key={mode} pressed={appearance.mode === mode} onClick={() => setAppearance({ mode })}>{t(`ux.look.mode.${mode}`)}</Pill>)}</div></Actions>
          <Checkbox checked={appearance.calm === true} onCheckedChange={calm => setAppearance({ calm })} label={t('ux.look.calm')} />
          <p className="ux-small">{t('appearance.local')}</p>
          <TextLink to="/arrange">{t('ux.look.arrange')}</TextLink>
        </Card>
      </Stack>
      <Stack><Preview /></Stack>
    </Grid>
  </>;
}
