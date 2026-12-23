import { useState } from 'react';
import { Actions, BackLink, Card, Grid, PageHead, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, FileInput, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { FIGURES, MiniDayBar, OUTLINE, PersonFigure } from '@/features/dayphase/DayBar';
import { IMAGE_LIMIT, setLook, useLooks, type Look } from '@/features/dayphase/looks';
import { personText, type DayPerson, type PersonState } from '@/features/dayphase/people';
import { useToday } from '@/features/dayphase/useDay';
import { t } from '@/i18n';

const COLOURS = ['blue', 'green', 'yellow'];
const STATES: PersonState[] = ['home', 'asleep', 'away', 'unknown'];

/** A square PNG or SVG as data, or the reason why it cannot be used. */
async function readImage(file: File): Promise<{ image: string } | { error: string }> {
  if (!['image/png', 'image/svg+xml'].includes(file.type)) return { error: t('ux.looks.image.type') };
  if (file.size > IMAGE_LIMIT) return { error: t('ux.looks.image.size') };
  const image = await new Promise<string>((done, failed) => { const reader = new FileReader(); reader.onload = () => done(String(reader.result)); reader.onerror = () => failed(reader.error); reader.readAsDataURL(file); });
  const probe = new Image();
  probe.src = image;
  try { await probe.decode?.(); } catch { return { error: t('ux.looks.image.broken') }; }
  return probe.naturalWidth === probe.naturalHeight ? { image } : { error: t('ux.looks.image.square') };
}

function Editor({ person, all }: { person: DayPerson; all: DayPerson[] }) {
  const { plan, now } = useToday();
  const looks = useLooks();
  const saved: Look = looks[person.id] ?? {};
  const [draft, setDraft] = useState<Look>(saved);
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<string | undefined>();
  const [problem, setProblem] = useState('');
  const [stored, setStored] = useState<boolean | null>(null);
  const shown: DayPerson = { ...person, ...draft, name: draft.name?.trim() || person.name };
  const changed = JSON.stringify(draft) !== JSON.stringify(saved);
  const change = (next: Look) => { setDraft(next); setStored(null); };
  const open = () => { setPicked(draft.image); setProblem(''); setPicking(true); };
  return <Grid>
    <Stack>
      <Card>
        <Field label={t('ux.looks.name')}>{props => <Input {...props} maxLength={40} value={draft.name ?? person.name} onChange={event => change({ ...draft, name: event.target.value })} />}</Field>
        <Field label={t('ux.looks.figure')}>{props => <Select {...props} value={shown.figure % FIGURES.length} onChange={event => change({ ...draft, figure: Number(event.target.value) })}>{FIGURES.map((_, index) => <option key={index} value={index}>{t(`ux.looks.figure.${index}`)}</option>)}</Select>}</Field>
        <Field label={t('ux.looks.colour')}>{props => <Select {...props} value={shown.colour % OUTLINE.length} onChange={event => change({ ...draft, colour: Number(event.target.value) })}>{COLOURS.map((colour, index) => <option key={colour} value={index}>{t(`ux.looks.colour.${colour}`)}</option>)}</Select>}</Field>
        <p className="ux-small">{t('ux.looks.local')}</p>
        <Actions>
          <Button onClick={open}>{t('ux.looks.image')}</Button>
          <Button variant="primary" disabled={!changed} disabledReason={t('ux.looks.unchanged')} onClick={() => setStored(setLook(person.id, draft))}>{t('ux.looks.apply')}</Button>
        </Actions>
        {stored !== null && <p role="status" className={stored ? 'text-ok' : 'text-warn'}>{t(stored ? 'ux.looks.applied' : 'ux.looks.notStored')}</p>}
      </Card>
    </Stack>
    <Stack>
      <Section title={t('ux.looks.preview')}>
        <Card>
          <div className="ux-crowd justify-center">{all.map(item => <PersonFigure key={item.id} person={item.id === person.id ? shown : item} />)}</div>
          {plan && <MiniDayBar plan={plan} now={now} />}
          <TextLink to="/day-phase">{t('ux.looks.onBar')}</TextLink>
        </Card>
      </Section>
      <Section title={t('ux.looks.states')}>
        <Rows>{STATES.map(state => <div key={state} className="ux-row"><PersonFigure person={{ ...shown, state }} /><span>{personText({ ...shown, state })}</span></div>)}</Rows>
      </Section>
    </Stack>
    <Dialog open={picking} onOpenChange={setPicking} title={t('ux.looks.image.title', { name: shown.name })} footer={<>
      <Button onClick={() => setPicking(false)}>{t('common.cancel')}</Button>
      {draft.image && <Button onClick={() => { const { image: _, ...rest } = draft; change(rest); setPicking(false); }}>{t('ux.looks.image.remove')}</Button>}
      <Button variant="primary" disabled={!picked || picked === draft.image} disabledReason={t('ux.looks.image.choose')} onClick={() => { change({ ...draft, image: picked }); setPicking(false); }}>{t('ux.looks.image.use')}</Button>
    </>}>
      <p>{t('ux.looks.image.rules')}</p>
      <div className="my-3"><PersonFigure person={{ ...shown, image: picked, state: 'away' }} /></div>
      <FileInput aria-label={t('ux.looks.image')} accept="image/png,image/svg+xml" onChange={async event => {
        const file = event.target.files?.[0];
        if (!file) return;
        const result = await readImage(file);
        if ('image' in result) { setPicked(result.image); setProblem(''); } else setProblem(result.error);
      }} />
      {problem && <Notice tone="warn">{problem}</Notice>}
    </Dialog>
  </Grid>;
}

/** Who stands on the day bar, and how each of them is told apart. */
export default function PeoplePage() {
  const today = useToday();
  const [chosen, setChosen] = useState('');
  const person = today.people.find(item => item.id === chosen) ?? today.people[0];
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('ux.looks.title')} sub={t('ux.looks.hint')} />
    {today.loading ? <Card><Spinner /></Card> : !person ? <Card><p>{t('ux.people.none')}</p></Card> : <Stack>
      {today.people.length > 1 && <Field label={t('ux.looks.who')}>{props => <Select {...props} value={person.id} onChange={event => setChosen(event.target.value)}>{today.people.map(item => <option key={item.id} value={item.id}>{item.name || t('ux.looks.you')}</option>)}</Select>}</Field>}
      <Editor key={person.id} person={person} all={today.people} />
    </Stack>}
  </>;
}
