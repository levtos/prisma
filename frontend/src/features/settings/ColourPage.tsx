import { useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { Actions, BackLink, Card, Grid, Hero, PageHead, Pill, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Field, Input } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { chooseWorld, PALETTES, ownPalette, useAppearance, worldId } from '@/lib/appearance';
import { isColour, madeReadable, previewStyle, SHADES, SHIPPED, unreadable, type ColourWorld, type Mode, type Shade, type Shades } from '@/lib/colours';
import { formatNumber } from '@/lib/format';
import { useHouseholdList } from '@/lib/householdList';
import { deepEqual } from '@/lib/json';
import { confirmSaved } from '@/lib/saved';
import { uuid } from '@/lib/uuid';

const HOME = '/settings/appearance';
export const coloursHref = (id: string, from?: string) => `${HOME}/colours/${encodeURIComponent(id)}${from ? `?from=${encodeURIComponent(from)}` : ''}`;
export const useColourWorlds = (enabled = true) => useHouseholdList<ColourWorld>('colour_worlds', enabled);
const freeName = (wanted: string, taken: string[]) => { let name = wanted; for (let count = 2; taken.includes(name.toLocaleLowerCase('de')); count += 1) name = `${wanted} ${count}`; return name.slice(0, 40); };

/** An answer, a hint and a button in the chosen colours, exactly as the pages draw them. */
export function ColourPreview({ shades, mode }: { shades: Shades; mode: Mode }) {
  return <div className="rounded-lg border border-line p-4" style={previewStyle(shades, mode)} data-testid={`preview-${mode}`}>
    <p className="ux-small">{t(`ux.look.mode.${mode}`)}</p>
    <Card className="mt-2 space-y-2">
      <Hero sub={t('ux.look.sample')}>{t('ux.look.answer')}</Hero>
      <p className="text-info">{t('ux.colours.primary')}</p><p className="text-ok">{t('ux.contract.valid')}</p><p className="text-warn">{t('ux.look.warning')}</p><p className="text-bad">{t('ux.colours.sampleBad')}</p>
      <div><span className="ux-button ux-button-primary inline-flex min-h-11 items-center rounded-md bg-button px-4 text-accent-fg">{t('ux.colours.sampleButton')}</span></div>
    </Card>
  </div>;
}

/** Making, naming, changing, copying and deleting an own colour world. */
export default function ColourPage() {
  const { id = 'new' } = useParams(); const [params] = useSearchParams(); const list = useColourWorlds(); const appearance = useAppearance();
  const from = params.get('from') ?? appearance.palette;
  const head = <BackLink to={HOME}>{t('ux.look.title')}</BackLink>;
  if (!list.ready) return <>{head}{list.failed ? <Notice tone="bad">{t('ux.colours.loadFailed')}</Notice> : <Spinner />}</>;
  const known = list.items.find(item => item.id === id);
  if (id !== 'new' && !known) return <>{head}<PageHead title={t('ux.colours.gone')} sub={t('ux.colours.gone.text')} /></>;
  const origin = list.items.find(item => ownPalette(item.id) === from); const shipped = PALETTES.find(name => name === from) ?? 'poppy';
  const start: ColourWorld = known ?? { id: '', name: freeName(t(origin ? 'ux.colours.copyName' : 'ux.colours.newName', { name: origin?.name ?? '' }), list.items.map(item => item.name.toLocaleLowerCase('de'))), ...(origin ? { light: origin.light, dark: origin.dark } : SHIPPED[shipped]) };
  return <>{head}<Editor key={`${id}:${from}`} start={{ ...start, light: { ...start.light, primary: start.light.primary ?? start.light.accent }, dark: { ...start.dark, primary: start.dark.primary ?? start.dark.accent } }} isNew={!known} list={list} /></>;
}

function Editor({ start, isNew, list }: { start: ColourWorld; isNew: boolean; list: ReturnType<typeof useColourWorlds> }) {
  const navigate = useNavigate(); const appearance = useAppearance(); const [seen] = useState(list.version);
  const [world, setWorld] = useState(start); const [mode, setMode] = useState<Mode>(appearance.resolved); const [removing, setRemoving] = useState(false);
  const shades = world[mode]; const change = (next: Partial<Shades>) => setWorld({ ...world, [mode]: { ...shades, ...next } });
  const whole = (['light', 'dark'] as const).every(side => SHADES.every(shade => isColour(world[side][shade])));
  const drawn = (side: Mode): Shades => Object.fromEntries(SHADES.map(shade => [shade, isColour(world[side][shade]) ? world[side][shade] : start[side][shade]])) as Shades;
  const trouble = (['light', 'dark'] as const).flatMap(side => unreadable(drawn(side)).map(row => ({ ...row, side }))); const here = trouble.filter(row => row.side === mode); const lost = trouble.some(row => row.lost);
  const name = world.name.trim(); const taken = list.items.some(item => item.id !== world.id && item.name.toLocaleLowerCase('de') === name.toLocaleLowerCase('de'));
  const dirty = isNew || !deepEqual(world, start);
  const guard = useEditorGuard(!isNew && dirty, () => void navigate(HOME), list.save.isPending, () => undefined);
  const save = () => {
    const stored = { ...world, id: world.id || uuid(), name };
    list.save.mutate({ version: seen, items: isNew ? [...list.items, stored] : list.items.map(item => item.id === stored.id ? stored : item) }, { onSuccess: () => { if (isNew || worldId(appearance.palette) === stored.id) chooseWorld(stored); confirmSaved(); guard.finish(); } });
  };
  const remove = () => { setRemoving(false); list.save.mutate({ version: seen, items: list.items.filter(item => item.id !== world.id) }, { onSuccess: () => { confirmSaved(); guard.finish(); } }); };
  const word = (shade: Shade) => t(`ux.colours.${shade}`);
  return <>
    <PageHead title={t(isNew ? 'ux.colours.new' : 'ux.colours.edit')} sub={t('ux.colours.sub')} />
    <Grid>
      <Stack><Card className="space-y-4">
        <Field label={t('ux.colours.name')} errors={!name ? [{ code: 'missing', message: t('ux.colours.nameFirst') }] : taken ? [{ code: 'taken', message: t('ux.colours.taken') }] : []}>{props => <Input {...props} maxLength={40} value={world.name} onChange={event => setWorld({ ...world, name: event.target.value })} />}</Field>
        <div role="group" aria-label={t('ux.colours.side')} className="ux-actions">{(['light', 'dark'] as const).map(side => <Pill key={side} pressed={mode === side} onClick={() => setMode(side)}>{t(`ux.look.mode.${side}`)}</Pill>)}</div>
        {SHADES.map(shade => { const value = shades[shade]; const right = isColour(value);
          return <Field key={`${mode}-${shade}`} label={word(shade)} hint={hasHint(shade) ? t(`ux.colours.${shade}.hint`) : undefined} errors={right ? [] : [{ code: 'colour', message: t('ux.colours.format') }]}>{props => <div className="flex items-center gap-2">
            <input type="color" aria-label={t('ux.colours.pick', { name: word(shade) })} className="h-11 w-14 shrink-0 cursor-pointer rounded-md border border-line-strong bg-transparent p-1" value={right ? value.toLowerCase() : '#000000'} onChange={event => change({ [shade]: event.target.value })} />
            <Input {...props} className="max-w-36 font-mono" maxLength={7} spellCheck={false} value={value} onChange={event => { const text = event.target.value.trim(); change({ [shade]: /^[0-9a-f]{6}$/i.test(text) ? `#${text}` : text }); }} />
          </div>}</Field>; })}
      </Card></Stack>
      <Stack>
        <Section title={t('ux.look.preview')}><div className="grid gap-3"><ColourPreview shades={drawn(mode)} mode={mode} /></div></Section>
        {trouble.length > 0 && <Card note className="space-y-2" role="status">
          {here.map(row => <p key={row.shade}>{t(`ux.colours.hard.${row.darker ? 'darker' : 'lighter'}`, { name: word(row.shade), on: word(row.on), ratio: formatNumber(row.ratio, 1) })}</p>)}
          {here.length < trouble.length && <p className="ux-small">{t('ux.colours.otherSide', { mode: t(`ux.look.mode.${mode === 'light' ? 'dark' : 'light'}`) })}</p>}
          {lost && <p className="text-bad">{t('ux.colours.lost')}</p>}
          <Actions><Button onClick={() => setWorld({ ...world, light: madeReadable(drawn('light')), dark: madeReadable(drawn('dark')) })}>{t('ux.colours.fix')}</Button></Actions>
        </Card>}
        {list.save.isError && <Notice tone="bad">{describeError(list.save.error)}</Notice>}
        <Actions>
          <Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button>
          <Button variant="primary" disabled={!dirty || !name || taken || !whole || lost || list.save.isPending} disabledReason={lost ? t('ux.colours.lost') : !whole ? t('ux.colours.format') : !dirty ? t('ux.sources.unchanged') : undefined} onClick={save}>{t('ux.colours.save')}</Button>
        </Actions>
        {!isNew && <Actions><Button onClick={() => void navigate(coloursHref('new', ownPalette(world.id)))}>{t('ux.colours.copy')}</Button><Button onClick={() => setRemoving(true)}>{t('ux.colours.delete')}</Button></Actions>}
      </Stack>
    </Grid>
    <ConfirmDialog open={removing} onOpenChange={setRemoving} title={t('ux.colours.delete.ask', { name: start.name })} description={t('ux.colours.delete.text')} confirmLabel={t('ux.colours.delete')} onConfirm={remove} />
    {guard.confirmation}
  </>;
}
const hasHint = (shade: Shade) => shade === 'surface' || shade === 'accent';
