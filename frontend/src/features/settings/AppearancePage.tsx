import { t } from '@/i18n';
import { TextLink } from '@/components/ui/blocks';
import { PageHeader, Panel, PanelHeader } from '@/components/ui/layout';
import { setAppearance, useAppearance, type Mode, type Palette } from '@/lib/appearance';

const MODES: Mode[] = ['system', 'light', 'dark'];
const PALETTES: Palette[] = ['poppy', 'graphit'];

function Choice<T extends string>({ legend, name, values, current, label, onChange }: { legend: string; name: string; values: T[]; current: T; label: (value: T) => string; onChange: (value: T) => void }) {
  return <fieldset className="space-y-1"><legend className="mb-1 text-sm font-medium">{legend}</legend>
    {values.map(value => <label key={value} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-[var(--radius)] px-2 text-sm hover:bg-raised">
      <input type="radio" name={name} value={value} checked={current === value} onChange={() => onChange(value)} className="size-5 accent-[var(--primary)]" />{label(value)}
    </label>)}
  </fieldset>;
}

/** Display choices live only in this browser (Kaleido kit rules): no server round trip. */
export default function AppearancePage() {
  const appearance = useAppearance();
  return <>
    <PageHeader title={t('nav.appearance')} description={t('appearance.intro')} />
    <Panel>
      <PanelHeader title={t('appearance.title')} description={t('appearance.local')} />
      <div className="grid gap-6 p-4 md:grid-cols-2">
        <Choice legend={t('appearance.mode')} name="mode" values={MODES} current={appearance.mode} label={mode => t(`appearance.mode.${mode}`)} onChange={mode => setAppearance({ mode })} />
        <Choice legend={t('appearance.palette')} name="palette" values={PALETTES} current={appearance.palette} label={palette => t(`appearance.palette.${palette}`)} onChange={palette => setAppearance({ palette })} />
      </div>
      <p role="status" className="border-t border-line px-4 py-3 text-sm text-muted">{t('appearance.now', { mode: t(`appearance.resolved.${appearance.resolved}`), palette: t(`appearance.palette.${appearance.palette}`) })}</p>
    </Panel>
    <TextLink to="/arrange">{t('ux.arrange.link')}</TextLink>
  </>;
}
