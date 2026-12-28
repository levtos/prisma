import { Plus } from 'lucide-react';
import { useId, useState } from 'react';
import { Actions, Card, Row, Rows, Section, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/layout';
import { DayMiniCard } from '@/features/dayphase/blocks';
import type { Asked } from '@/features/ask/ask';
import { t } from '@/i18n';
import { localDay, whenLabel } from '@/lib/when';
import type { Happened } from './happened';
import { PinsDialog, usePins } from './pins';
import { useHappened } from './useHappened';

/** The overview consists of these blocks. Each brings its own heading and data and can stand on any page. */
export const OVERVIEW_VIEW = 'overview.alpha7';
export const OVERVIEW_BLOCKS = ['contracts', 'dayphase', 'events'];

const FIRST = ['presence.household_occupied', 'sleep.state_view', 'opening_zone.facts', 'climate.room_temperature', 'climate.outdoor_temperature', 'opening.single_contact', 'opening.dual_contact', 'presence.location', 'climate.room_humidity'];
/** What somebody pinned, in their order. Without a choice of their own: up to four answers that say most
 * about the moment, one per kind first, then more of the same. */
export function rightNow(asked: Asked[], pinned: string[] = [], count = 4): Asked[] {
  const chosen = pinned.flatMap(id => asked.find(item => item.id === id) ?? []);
  if (chosen.length) return chosen;
  const useful = asked.filter(item => item.enabled && item.question && item.typeId !== 'day.phase');
  const rank = (item: Asked) => { const index = FIRST.indexOf(item.typeId); return (index < 0 ? FIRST.length : index) + (item.known ? 0 : 100); };
  const sorted = [...useful].sort((a, b) => rank(a) - rank(b)); const seen = new Set<string>();
  const one = sorted.filter(item => !seen.has(item.typeId) && !!seen.add(item.typeId));
  return [...one.filter(item => item.known), ...sorted.filter(item => item.known && !one.includes(item)), ...one.filter(item => !item.known)].slice(0, count).sort((a, b) => sorted.indexOf(a) - sorted.indexOf(b));
}

/** A question with its answer as one tappable line. */
export function AskRow({ item, name = false, sub, selected, onClick, to }: { item: Asked; name?: boolean; sub?: string; selected?: boolean; onClick?: () => void; to?: string }) {
  const under = sub ?? (name && item.question ? item.name : undefined);
  const target = onClick ? undefined : to ?? `/contracts/view/${encodeURIComponent(item.id)}`;
  const first = <Row answer icon={item.icon} title={item.title} sub={under} value={item.answer} tone={item.unsure ? 'warn' : undefined} to={target} onClick={onClick} selected={selected} />;
  return !item.also ? first : <>{first}
    <Row answer icon={item.icon} title={item.also.question} sub={under} value={item.also.answer} tone={item.also.unsure ? 'warn' : undefined} to={target} onClick={onClick} selected={selected} />
  </>;
}

export function RightNowBlock({ asked, pending }: { asked: Asked[]; pending?: boolean }) {
  const pins = usePins(); const [arrange, setArrange] = useState(false);
  const shown = rightNow(asked, pins.pinned); const own = shown.some(item => pins.pinned.includes(item.id));
  return <Section title={t('ux.now.title')}>
    {pending || pins.loading ? <Card><Spinner /></Card> : shown.length ? <Rows>{shown.map(item => <AskRow key={item.id} item={item} />)}</Rows> : <Card>{t('ux.now.none')}</Card>}
    {arrange && <PinsDialog asked={asked} onClose={() => setArrange(false)} />}
    <Actions className="mt-2 gap-x-5">{own && <Button variant="ghost" onClick={() => setArrange(true)}>{t('ux.pins.arrange')}</Button>}<TextLink to="/contracts/list/all">{t('ux.now.all')}</TextLink><TextLink icon={Plus} to="/contracts/list/all?new=1">{t('alpha7.overview.newContract')}</TextLink></Actions>
  </Section>;
}

export const DayPhaseBlock = () => <Section title={t('nav.dayPhase')}><DayMiniCard /></Section>;

export function HappenedRows({ events, now }: { events: Happened[]; now: number }) {
  return <Rows role="list">{events.map(event => <div role="listitem" key={event.id}><Row title={<time dateTime={event.at}>{whenLabel(event.at, now)}</time>} sub={event.trouble ? <span className="text-warn">{event.text}</span> : event.text} to={event.to} /></div>)}</Rows>;
}

export function HappenedBlock({ now, limit = 3 }: { now: number; limit?: number }) {
  const { events, pending, failed } = useHappened(); const heading = useId();
  const today = events.filter(event => localDay(event.at) === localDay(now)).slice(0, limit);
  return <Section title={<span id={heading}>{t('ux.happened.title')}</span>}>
    {failed && <p role="alert" className="mb-2 text-bad">{t('ux.happened.failed')}</p>}
    {pending ? <Card><Spinner /></Card> : today.length ? <HappenedRows events={today} now={now} /> : !failed && <Card>{t('ux.happened.none')}</Card>}
    <Actions className="mt-2 gap-x-5"><TextLink to="/events">{t('ux.happened.all')}</TextLink><TextLink to="/import-export">{t('ux.happened.files')}</TextLink><TextLink to="/jobs">{t('ux.happened.jobs')}</TextLink></Actions>
  </Section>;
}
