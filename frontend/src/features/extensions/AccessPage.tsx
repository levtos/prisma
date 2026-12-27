import { copyText } from '@/lib/copyText';
import { useQueryClient } from '@tanstack/react-query';
import { Ban, BookOpen, Copy, Eye, EyeOff, Hand, History, KeyRound } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useParams } from 'react-router';
import { Actions, BackLink, ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog, Dialog } from '@/components/ui/dialog';
import { Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { clockOf } from '@/lib/when';
import { accessName, refusalText, useOverview, type Access, type Budget, type Mode } from './server';

const RIGHTS = ['read', 'prepare', 'switch'] as const;
type Right = typeof RIGHTS[number];
const ICON = { off: Ban, read: BookOpen, prepare: KeyRound, switch: KeyRound } as const;

function List({ access, budget }: { access: Access[]; budget: Budget }) {
  return <>
    <BackLink to="/settings">{t('ux.tools.back')}</BackLink>
    <PageHead title={t('ux.settings.access')} sub={t('ux.access.sub')} />
    <Grid>
      <Stack>
        <Section title={t('ux.access.who')}>
          <Rows>{access.map(row => <Row key={row.name} icon={ICON[row.mode]} title={accessName(row.name)} sub={t(row.name === 'mcp' ? `ux.access.ai.${row.mode}` : `ux.access.row.${row.mode}`)} to={`/settings/keys/${row.name}`} />)}</Rows>
        </Section>
        <Section title={t('ux.access.experts')}>
          <Rows><Row title={t('ux.access.roles')} sub={t('ux.access.roles.sub')} to="/settings/keys/all" /></Rows>
        </Section>
      </Stack>
      <Stack>
        <Card>
          <Hero as="h2" sub={t('ux.access.shared')}>{budget.limit === 1 ? t('ux.access.perHour.one') : t('ux.access.perHour', { count: budget.limit })}</Hero>
          <div><TextLink to="/settings/keys/limit">{t('ux.access.limit.change')}</TextLink></div>
          <Rows>
            <Row icon={Hand} title={t('ux.decide.waiting')} sub={t('ux.access.waiting.sub')} to="/changes/waiting" />
            <Row icon={History} title={t('ux.ai.title')} sub={t('ux.access.activity.sub')} to="/changes/ai" />
          </Rows>
        </Card>
      </Stack>
    </Grid>
  </>;
}

/** The new key, kept only here: not in a cache, not in the address, gone when you leave. */
function OnceKey({ token, until, onHide }: { token: string; until: string | null; onHide: () => void }) {
  const [shown, setShown] = useState(false);
  const [copied, setCopied] = useState<boolean>();
  const copy = async () => {
    const success = await copyText(token);
    setCopied(success);
    if (!success) setShown(true);
  };
  return <>
    <BackLink to="/settings/keys">{t('ux.settings.access')}</BackLink>
    <PageHead title={t('ux.access.once.title')} sub={t('ux.access.once.sub')} />
    <Card>
      <Hero as="h2" sub={t('ux.access.once.help')}>{t('ux.access.once.area')}</Hero>
      {until && <p className="text-warn">{t('ux.access.overlap', { time: clockOf(until) })}</p>}
      <div className="flex flex-wrap gap-2">
        <Input readOnly aria-label={t('ux.access.once.field')} type={shown ? 'text' : 'password'} value={token} className="min-h-11 min-w-60 flex-1 font-mono" />
        <Button onClick={() => setShown(!shown)}>{shown ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />} {t(shown ? 'ux.access.once.hide' : 'ux.access.once.show')}</Button>
        <Button onClick={() => void copy()}><Copy size={16} aria-hidden="true" /> {t('ux.access.once.copy')}</Button>
      </div>
      {copied !== undefined && <p role="status" className="ux-small">{t(copied ? 'ux.access.once.copied' : 'ux.access.once.copyFailed')}</p>}
      <Actions><Button variant="primary" onClick={onHide}>{t('ux.access.once.done')}</Button></Actions>
    </Card>
  </>;
}

function Choice({ value, onChange }: { value: Right; onChange: (value: Right) => void }) {
  return <fieldset className="space-y-1">
    <legend className="mb-1 font-medium">{t('ux.access.rights.question')}</legend>
    {RIGHTS.map(right => <label key={right} className="flex min-h-11 items-center gap-3">
      <input type="radio" name="right" className="size-5 shrink-0" checked={value === right} onChange={() => onChange(right)} />
      <span>{t(`ux.access.row.${right}`)}</span>
    </label>)}
  </fieldset>;
}

type Asked = 'brake' | 'renew' | 'rights';
type Done = { kind: 'key'; token: string; until: string | null } | { kind: 'prepare' | 'off' };

function Detail({ row }: { row: Access }) {
  const client = useQueryClient();
  const [asked, setAsked] = useState<Asked>();
  const [done, setDone] = useState<Done>();
  const [right, setRight] = useState<Right>(row.mode === 'off' ? 'read' : row.mode);
  const [overlap, setOverlap] = useState('0');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const name = accessName(row.name);
  const hasKey = row.issued && row.mode !== 'off';
  const ask = (next: Asked) => { setError(''); setRight(row.mode === 'off' ? 'read' : row.mode); setOverlap('0'); setAsked(next); };

  /** One request, never repeated on its own. A view appears only for what the server confirmed. */
  const send = async (mode: Mode, key?: { overlap: number }) => {
    setBusy(true); setError('');
    try {
      const reply = await extensions<{ mode: Mode; token: string | null; overlap_until: string | null }>('access', { name: row.name, mode, ...(key && { rotate: true, overlap_minutes: key.overlap }) });
      if (reply.token) setDone({ kind: 'key', token: reply.token, until: reply.overlap_until });
      else if (asked === 'brake' && (reply.mode === 'off' || reply.mode === 'prepare')) setDone({ kind: reply.mode });
    } catch (failure) { setError(key ? t('ux.access.renew.unsure', { reason: refusalText(failure) }) : refusalText(failure)); }
    finally { setAsked(undefined); setBusy(false); void client.invalidateQueries({ queryKey: ['extensions'] }); }
  };

  if (done?.kind === 'key') return <OnceKey token={done.token} until={done.until} onHide={() => setDone(undefined)} />;
  if (done) return <>
    <BackLink to="/settings/keys">{t('ux.settings.access')}</BackLink>
    <PageHead title={t(`ux.access.done.${done.kind}`)} sub={t('ux.access.done.sub', { name })} />
    <Card>
      <Hero as="h2" sub={t(`ux.access.done.${done.kind}.text`)}>{t(`ux.access.done.${done.kind}`)}</Hero>
      <Actions><ButtonLink to="/changes/ai">{t('ux.access.past')}</ButtonLink></Actions>
    </Card>
  </>;

  return <>
    <BackLink to="/settings/keys">{t('ux.settings.access')}</BackLink>
    <PageHead title={t('ux.access.title', { name })} sub={t(`ux.access.belongs.${row.name}`)} />
    {error && <Notice tone="bad">{error}</Notice>}
    <Grid>
      <Stack>
        <Card>
          <Hero as="h2" sub={t(`ux.access.help.${row.mode}`)}>{t(`ux.access.head.${row.mode}`)}</Hero>
          {row.overlap_until && <p className="text-warn">{t('ux.access.overlap', { time: clockOf(row.overlap_until) })}</p>}
          <Actions>
            {hasKey ? <Button variant="primary" onClick={() => ask('brake')}>{t('ux.access.brake')}</Button>
              : <Button variant="primary" onClick={() => ask('renew')}>{t('ux.access.create')}</Button>}
          </Actions>
        </Card>
      </Stack>
      <Stack>
        <Rows>
          {hasKey && <Row title={t('ux.access.renew')} onClick={() => ask('renew')} />}
          {hasKey && <Row title={t('ux.access.rights')} onClick={() => ask('rights')} />}
          <Row title={t('ux.access.past')} to="/changes/ai" />
        </Rows>
      </Stack>
    </Grid>

    <Dialog open={asked === 'brake'} onOpenChange={open => !open && setAsked(undefined)} title={t('ux.access.brake.title', { name })}>
      {asked === 'brake' && <>
        <p>{t('ux.access.brake.lock')}</p>
        {row.mode === 'switch' && <p className="mt-4">{t('ux.access.brake.prepare')}</p>}
        <Actions className="mt-4">
          <Button onClick={() => setAsked(undefined)}>{t('ux.tools.cancel')}</Button>
          {row.mode === 'switch' && <Button disabled={busy} onClick={() => void send('prepare')}>{t('ux.access.done.prepare')}</Button>}
          <Button variant="primary" disabled={busy} onClick={() => void send('off')}>{t('ux.access.brake.now')}</Button>
        </Actions>
      </>}
    </Dialog>

    <ConfirmDialog open={asked === 'renew'} onOpenChange={open => !open && setAsked(undefined)} busy={busy}
      title={t(hasKey ? 'ux.access.renew.title' : 'ux.access.create.title')}
      description={hasKey ? <span className="text-warn">{overlap === '0' ? t('ux.access.renew.now') : t('ux.access.renew.later', { minutes: overlap })}</span> : t('ux.access.create.help')}
      confirmLabel={t(hasKey ? 'ux.access.renew.confirm' : 'ux.access.create')}
      onConfirm={() => void send(hasKey ? row.mode : right, { overlap: hasKey ? Number(overlap) : 0 })}>
      {hasKey ? <label className="block">
        <span className="mb-1 block font-medium">{t('ux.access.renew.old')}</span>
        <Select className="min-h-11 w-full" value={overlap} onChange={event => setOverlap(event.target.value)}>
          <option value="0">{t('ux.access.renew.old.none')}</option>
          <option value="5">{t('ux.access.renew.old.minutes', { minutes: 5 })}</option>
          <option value="15">{t('ux.access.renew.old.minutes', { minutes: 15 })}</option>
        </Select>
      </label> : <Choice value={right} onChange={setRight} />}
    </ConfirmDialog>

    <ConfirmDialog open={asked === 'rights'} onOpenChange={open => !open && setAsked(undefined)} busy={busy}
      title={t('ux.access.rights.title', { name })} description={t('ux.access.rights.help')} confirmLabel={t('ux.access.rights')}
      confirmDisabled={right === row.mode} onConfirm={() => void send(right)}>
      <Choice value={right} onChange={setRight} />
    </ConfirmDialog>
  </>;
}

function Limit({ budget }: { budget: Budget }) {
  const client = useQueryClient();
  const [value, setValue] = useState(String(budget.limit));
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const number = /^\s*\d{1,4}\s*$/.test(value) ? Number(value) : 0;
  const check = (event: FormEvent) => {
    event.preventDefault(); setSaved(false); setError('');
    const invalid = number < 1 || number > 1000;
    setWrong(invalid);
    if (!invalid) setAsking(true);
  };
  const save = async () => {
    setBusy(true);
    try { await extensions('policy', { limit: number }); await client.invalidateQueries({ queryKey: ['extensions'] }); setSaved(true); }
    catch (failure) { setError(refusalText(failure)); }
    finally { setAsking(false); setBusy(false); }
  };
  return <>
    <BackLink to="/settings/keys">{t('ux.settings.access')}</BackLink>
    <PageHead title={t('ux.access.limit.title')} sub={t('ux.access.limit.sub')} />
    <Card>
      <form className="ux-stack" onSubmit={check}>
        <label className="block">
          <span className="mb-1 block">{t('ux.access.limit.field')}</span>
          <Input className="min-h-11 w-full" inputMode="numeric" value={value} aria-invalid={wrong || undefined} onChange={event => { setValue(event.target.value); setWrong(false); setSaved(false); }} />
        </label>
        {wrong && <p role="alert" className="text-bad">{t('ux.access.limit.range')}</p>}
        <p className="ux-small">{t('ux.access.limit.help')}</p>
        {error && <Notice tone="bad">{error}</Notice>}
        {saved && <p role="status" className="text-ok">{t('ux.access.limit.saved')}</p>}
        <Actions><Button type="submit" variant="primary">{t('ux.access.limit.check')}</Button></Actions>
      </form>
    </Card>
    <ConfirmDialog open={asking} onOpenChange={setAsking} busy={busy} title={t('ux.access.limit.confirm', { count: number })}
      description={t('ux.access.limit.effect', { limit: budget.limit, used: budget.used })} confirmLabel={t('ux.access.limit.save')} onConfirm={() => void save()} />
  </>;
}

export default function AccessPage() {
  const { access } = useParams();
  const overview = useOverview();
  if (overview.isError) return <Notice tone="bad">{refusalText(overview.error)}</Notice>;
  if (!overview.data) return <Spinner />;
  const rows = overview.data.access;
  if (!rows) return <Card><p>{t('ux.access.onlyYou')}</p><p className="ux-small"><TextLink to="/settings/keys/all">{t('ux.access.roles')}</TextLink></p></Card>;
  if (access === 'limit') return <Limit budget={overview.data.budget} />;
  const row = rows.find(item => item.name === access);
  return row ? <Detail key={row.name} row={row} /> : <List access={rows} budget={overview.data.budget} />;
}
