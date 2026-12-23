import { useState } from 'react';
import { Actions, BackLink, Card, Grid, PageHead, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/controls';
import { Dialog } from '@/components/ui/dialog';
import { Field, FileInput, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { FIGURES, MiniDayBar, OUTLINE, PersonFigure } from '@/features/dayphase/DayBar';
import { decideOwnChoices, IMAGE_LIMIT, useLooks, type Look } from '@/features/dayphase/looks';
import { personText, type DayPerson, type PersonState } from '@/features/dayphase/people';
import { useToday } from '@/features/dayphase/useDay';
import { t } from '@/i18n';
import { ApiError } from '@/lib/api';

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

/** Why the server did not keep it, in words; the server checks every picture itself. */
function refused(error: unknown): string {
  const code = error instanceof ApiError ? error.code : '';
  if (code === 'person_look_conflict') return t('ux.looks.conflict');
  if (code === 'person_image_unsafe') return t('ux.looks.image.unsafe');
  if (code === 'person_image_type') return t('ux.looks.image.type');
  if (code === 'person_image_size') return t('ux.looks.image.size');
  if (code === 'person_image_square') return t('ux.looks.image.square');
  if (code === 'person_image_broken') return t('ux.looks.image.broken');
  return t('ux.looks.notStored');
}

const same = (first: Look, second: Look | undefined) => !!second && (['name', 'figure', 'colour', 'image'] as const).every(key => first[key] === second[key]);

/** What this browser held before persons belonged to the household: offered once, never taken silently. */
function Takeover({ people }: { people: DayPerson[] }) {
  const { own, stored, save } = useLooks();
  const [picked, setPicked] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const offered = people.filter(person => own[person.id] && !same(own[person.id]!, stored[person.id]));
  if (!offered.length) return null;
  // Something already stored is only replaced when you tick it yourself.
  const chosen = (id: string) => picked[id] ?? !stored[id];
  const takeOver = async () => {
    setBusy(true); setProblem('');
    try {
      for (const person of offered) if (chosen(person.id)) await save(person.id, own[person.id]!);
      decideOwnChoices();
    } catch (error) { setProblem(refused(error)); }
    setBusy(false);
  };
  return <Card note>
    <h2 className="ux-h2">{t('ux.looks.takeover.title')}</h2>
    <p className="mt-1">{t('ux.looks.takeover.body')}</p>
    <div className="my-2">{offered.map(person => <div key={person.id}>
      <Checkbox checked={chosen(person.id)} onCheckedChange={value => setPicked(before => ({ ...before, [person.id]: value }))} label={own[person.id]!.name ?? (person.name || t('ux.looks.you'))} />
      {stored[person.id] && <p className="ux-small">{t('ux.looks.takeover.replaces')}</p>}
    </div>)}</div>
    <Actions>
      <Button variant="primary" disabled={busy || !offered.some(person => chosen(person.id))} disabledReason={t('ux.looks.takeover.choose')} onClick={() => void takeOver()}>{t('ux.looks.takeover.yes')}</Button>
      <Button disabled={busy} onClick={decideOwnChoices}>{t('ux.looks.takeover.no')}</Button>
    </Actions>
    {problem && <Notice tone="warn">{problem}</Notice>}
  </Card>;
}

function Editor({ person, all }: { person: DayPerson; all: DayPerson[] }) {
  const { plan, now } = useToday();
  const { looks, save } = useLooks();
  const saved: Look = looks[person.id] ?? {};
  // Without an edit of your own the form follows what the household stores.
  const [edit, setEdit] = useState<Look | null>(null);
  const draft = edit ?? saved;
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<string | undefined>();
  const [problem, setProblem] = useState('');
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const shown: DayPerson = { ...person, ...draft, image: edit ? edit.image : person.image, name: draft.name?.trim() || person.name };
  const changed = edit !== null && !same(edit, saved);
  const change = (next: Look) => { setEdit(next); setResult(null); };
  const open = () => { setPicked(draft.image); setProblem(''); setPicking(true); };
  const apply = async () => {
    setBusy(true); setResult(null);
    try { await save(person.id, draft); setEdit(null); setResult({ ok: true, text: t('ux.looks.applied') }); }
    catch (error) { setResult({ ok: false, text: refused(error) }); }
    setBusy(false);
  };
  return <Grid>
    <Stack>
      <Card>
        <Field label={t('ux.looks.name')}>{props => <Input {...props} maxLength={40} value={draft.name ?? person.name} onChange={event => change({ ...draft, name: event.target.value })} />}</Field>
        <Field label={t('ux.looks.figure')}>{props => <Select {...props} value={shown.figure % FIGURES.length} onChange={event => change({ ...draft, figure: Number(event.target.value) })}>{FIGURES.map((_, index) => <option key={index} value={index}>{t(`ux.looks.figure.${index}`)}</option>)}</Select>}</Field>
        <Field label={t('ux.looks.colour')}>{props => <Select {...props} value={shown.colour % OUTLINE.length} onChange={event => change({ ...draft, colour: Number(event.target.value) })}>{COLOURS.map((colour, index) => <option key={colour} value={index}>{t(`ux.looks.colour.${colour}`)}</option>)}</Select>}</Field>
        <p className="ux-small">{t('ux.looks.shared')}</p>
        <Actions>
          <Button onClick={open}>{t('ux.looks.image')}</Button>
          <Button variant="primary" disabled={!changed || busy} disabledReason={t('ux.looks.unchanged')} onClick={() => void apply()}>{t('ux.looks.apply')}</Button>
        </Actions>
        {result && <p role="status" className={result.ok ? 'text-ok' : 'text-warn'}>{result.text}</p>}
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
        const read = await readImage(file);
        if ('image' in read) { setPicked(read.image); setProblem(''); } else setProblem(read.error);
      }} />
      {problem && <Notice tone="warn">{problem}</Notice>}
    </Dialog>
  </Grid>;
}

/** Who stands on the day bar, and how each of them is told apart. */
export default function PeoplePage() {
  const today = useToday();
  const { loading, failed } = useLooks();
  const [chosen, setChosen] = useState('');
  const person = today.people.find(item => item.id === chosen) ?? today.people[0];
  return <>
    <BackLink to="/settings">{t('alpha7.nav.settings')}</BackLink>
    <PageHead title={t('ux.looks.title')} sub={t('ux.looks.hint')} />
    {today.loading || loading ? <Card><Spinner /></Card> : !person ? <Card><p>{t('ux.people.none')}</p></Card> : <Stack>
      {failed && <Notice tone="warn">{t('ux.looks.unreachable')}</Notice>}
      {!failed && <Takeover people={today.people} />}
      {today.people.length > 1 && <Field label={t('ux.looks.who')}>{props => <Select {...props} value={person.id} onChange={event => setChosen(event.target.value)}>{today.people.map(item => <option key={item.id} value={item.id}>{item.name || t('ux.looks.you')}</option>)}</Select>}</Field>}
      <Editor key={person.id} person={person} all={today.people} />
    </Stack>}
  </>;
}
