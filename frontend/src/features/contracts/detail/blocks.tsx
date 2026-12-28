import { DoorClosed, FileText, Grid2X2, ShieldAlert, ShieldCheck } from 'lucide-react';
import { useMemo, type ReactNode } from 'react';
import { Card, Hero, Row, Rows, Section, TextLink } from '@/components/ui/blocks';
import { openMembers } from '@/features/ask/ask';
import { openingNoun, placeInName, sentence } from '@/features/ask/words';
import { definitionHref } from '@/features/authoring/ObjectReadLinks';
import { asArray, str } from '@/features/authoring/model';
import { t } from '@/i18n';
import { isObject } from '@/lib/json';
import { cn } from '@/lib/utils';
import { clockOf, daysAgo, localDay, midnight, sinceText, spanOf, whenText } from '@/lib/when';
import { groupedInputs } from '../presentation';
import { changeCount, seriesNames, stretches, useRecorded } from './changes';
import { HistoryStatus } from './HistoryView';
import { valuesOf } from './LimitsPage';
import { detailHref, usersOf, type Detail } from './useDetail';
import { reportOf, whySteps, zoneKind } from './why';

/** The blocks of the contract detail. Each brings its own heading and stands on its own. */
export const sinceClock = (at: string, now: number) => daysAgo(at, now) === 0 ? t('ux.contract.today', { time: clockOf(at) }) : sinceText(at, now);
export const answerFieldOf = (detail: Detail) => detail.envelope && (seriesNames(detail).core.map(name => detail.envelope!.fields[name]).find(Boolean) ?? null);
/** More than one report goes into the answer: then the way to it is worth a list of its own. */
export const manyReports = (detail: Detail) => detail.asked.typeId === 'opening_zone.facts' || groupedInputs(detail.sources).length > 1;

export function AnswerBlock({ detail, children }: { detail: Detail; children?: ReactNode }) {
  const { asked, now, stale, envelope, validUntil } = detail; const field = answerFieldOf(detail); const many = manyReports(detail);
  const measured = field?.measured_at; const held = field?.status === 'held'; const sure = asked.known && !stale && !held && envelope?.contract_health === 'healthy';
  const since = asked.since ? many && now - Date.parse(asked.since) >= 60_000 ? t('ux.contract.sinceSpan', { since: sinceClock(asked.since, now), span: spanOf(now - Date.parse(asked.since)) }) : t('ux.contract.sinceOnly', { since: sinceClock(asked.since, now) }) : '';
  // The answer can begin after the last report, for example when a time is reached. Then it was checked later than reported.
  const moments = [measured, envelope?.computed_at].map(value => Date.parse(value ?? '')).filter(Number.isFinite);
  const checked = measured ? Math.max(...moments, asked.since ? Date.parse(asked.since) || 0 : 0) : null;
  const fits = !measured || !asked.since || Date.parse(measured) >= Date.parse(asked.since);
  const trust = stale ? 'old' : held ? 'held' : 'unsure';
  return <Card>
    <Hero as="h2" sub={many || !checked ? since || undefined : [since, t('ux.contract.checked', { when: whenText(checked, now) })].filter(Boolean).join(' · ')}><span className={cn(asked.unsure && 'text-warn')}>{asked.answer}</span></Hero>
    {asked.also && <div><p className="ux-small">{asked.also.question}</p><p className={cn(asked.also.unsure && 'text-warn')}>{asked.also.answer}</p></div>}
    {many && measured && <p className="ux-small">{[fits ? t('ux.contract.lastReport', { when: whenText(measured, now) }) : t('ux.contract.checked', { when: whenText(checked!, now) }), validUntil && validUntil > now && t('ux.contract.validUntil', { time: clockOf(validUntil) })].filter(Boolean).join(' · ')}</p>}
    {sure ? many ? <span className="ux-badge self-start"><ShieldCheck size={18} strokeWidth={1.75} aria-hidden="true" />{t('ux.contract.trust')}</span> : <p className="text-ok">{t('ux.contract.valid')}</p>
      : (stale || held || asked.known || asked.unsure) && <span className="ux-badge ux-badge-warn self-start"><ShieldAlert size={18} strokeWidth={1.75} aria-hidden="true" />{t(`ux.contract.${trust}`)}</span>}
    {children}
  </Card>;
}

export const WhyRows = ({ detail }: { detail: Detail }) => <Rows>{whySteps(detail).map((step, index) => <Row key={index} {...step} />)}</Rows>;
export const WhyBlock = ({ detail }: { detail: Detail }) => <Section title={t('ux.contract.why')}><WhyRows detail={detail} /></Section>;

/** Source, rule and limits of an answer that has only one report. */
export function WhenceBlock({ detail }: { detail: Detail }) {
  const input = groupedInputs(detail.sources)[0]; const type = str(detail.contract.type_id); const version = Number(detail.contract.type_version);
  const limits = limitsContract(detail) ?? (valuesOf(detail).length ? detail.id : null);
  return <Section title={t('ux.contract.whence')}><Rows>
    {input && <Row icon={detail.asked.icon} title={t('ux.contract.sourceLink')} sub={reportOf(input, detail).title} to={input.href} />}
    <Row title={t('ux.contract.ruleLink')} to={definitionHref(type, version)} />
    {limits && <Row title={t(limitsContract(detail) ? 'ux.contract.limitsLink' : 'ux.values.link')} to={detailHref(limits, 'limits')} />}
  </Rows></Section>;
}
/** The distance contract whose limits decide about being at home, found through the declared inputs or as the only one. */
export function limitsContract(detail: Detail): string | null {
  if (!/^presence\./.test(detail.asked.typeId)) return null;
  const bands = asArray(detail.config.contracts).filter(isObject).filter(row => row.type_id === 'presence.distance_band' && row.enabled !== false).map(row => str(row.contract_id));
  return bands.includes(detail.id) ? detail.id : bands.length === 1 ? bands[0]! : null;
}

const OPEN_COLOR = 'var(--phase-morning)';
/** The local day as one bar; open times and hits stand out, gaps are hatched. */
export function TodayBlock({ detail }: { detail: Detail }) {
  const { asked, now, envelope } = detail; const name = seriesNames(detail).core[0] ?? 'value'; const opening = /^opening/.test(asked.typeId);
  const start = useMemo(() => midnight(now), [localDay(now)]); // eslint-disable-line react-hooks/exhaustive-deps
  const recorded = useRecorded(detail.id, envelope, { from: start });
  if (detail.fields[name]?.type === 'number' || detail.fields[name]?.type === 'timestamp') return null;
  const parts = stretches(recorded.changes, detail, name, start, now); const lit = (value: unknown) => opening ? value === true || value === 'open' : value === true;
  const open = parts.filter(part => lit(part.value)).length; const changes = changeCount(parts);
  // Tilted is an answer of its own: neither "open" nor "nothing happened" (#345).
  const tilts = !opening ? [] : asked.typeId === 'opening_zone.facts' ? stretches(recorded.changes, detail, 'any_tilted', start, now).filter(part => part.value === true) : parts.filter(part => part.value === 'tilted');
  const count = opening ? open : changes; const key = `ux.contract.day.${opening ? 'open' : 'changes'}${count > (opening ? 2 : 1) ? 'N' : count}`;
  const tilted = t(`ux.contract.day.tilted${tilts.length > 2 ? 'N' : tilts.length || 1}`, { count: tilts.length });
  const summary = !tilts.length ? t(key, { count }) : open ? t('ux.contract.day.both', { open: t(key, { count }), tilted }) : sentence(tilted);
  const at = (moment: number) => `${Math.max(0, Math.min(100, (moment - start) / (now - start) * 100))}%`;
  const binary = opening || detail.fields[name]?.type === 'bool';
  return <Section title={t('ux.contract.day')}><Card>
    {!recorded.changes ? <HistoryStatus recorded={recorded}>{null}</HistoryStatus> : <>
      {binary && <div><div role="img" aria-label={parts.map(part => `${clockOf(part.start)} ${part.text}`).join(', ')} className="relative h-[18px] overflow-hidden rounded bg-raised">
        {tilts.map(part => <span key={`tilted-${part.start}`} className="absolute inset-y-0 min-w-[2px] opacity-50" style={{ left: at(part.start), width: `calc(${at(part.end)} - ${at(part.start)})`, background: OPEN_COLOR }} />)}
        {parts.filter(part => part.gap || part.value === null || lit(part.value)).map(part => <span key={part.start} className={cn('absolute inset-y-0 min-w-[2px]', (part.gap || part.value === null) && 'ux-hatch')} style={{ left: at(part.start), width: `calc(${at(part.end)} - ${at(part.start)})`, background: part.gap || part.value === null ? undefined : opening ? OPEN_COLOR : 'var(--accent)' }} />)}
      </div><p className="ux-small mt-1.5 flex justify-between"><span>{t('ux.contract.day.start')}</span><span>{t('ux.contract.day.now')}</span></p></div>}
      <div><TextLink to={detailHref(detail.id, undefined, '?tab=history')}>{t('ux.contract.day.toHistory', { text: summary })}</TextLink></div>
    </>}
  </Card></Section>;
}
/** "Deine Fenster": every member of a zone with its state. */
export function MembersBlock({ detail }: { detail: Detail }) {
  const members = openMembers(detail.contract, { config: detail.config, live: detail.live });
  if (!members.length) return null;
  return <Section title={t(`ux.contract.members.${zoneKind(detail)}`)}><Rows>{members.map(member => {
    const place = placeInName(member.name)?.replace(/^(im|in der|am|auf dem|auf der|unter dem|neben der)\s+/i, ''); const unknown = !member.value;
    return <Row key={member.id} icon={openingNoun(member.name)?.kind === 'door' ? DoorClosed : Grid2X2} title={place && zoneKind(detail) !== 'any' ? sentence(place) : member.name} value={unknown ? t('ux.ask.unknown') : t(`ux.ask.opening.state.${member.value!}`)} tone={unknown ? 'warn' : undefined} to={detailHref(member.id)} />;
  })}</Rows></Section>;
}

const SHOWN = 4;
export function UserRow({ id, detail }: { id: string; detail: Detail }) {
  const item = detail.answers.find(row => row.id === id);
  return item ? <Row icon={item.icon} title={item.title} sub={item.question ? item.name : undefined} value={detail.live ? item.answer : t('ux.loading')} tone={item.unsure ? 'warn' : undefined} answer to={detailHref(id)} /> : null;
}
export function UsersBlock({ detail }: { detail: Detail }) {
  const users = usersOf(detail.id, detail.config).filter(user => !user.via);
  return <Section title={t('ux.contract.users')}><Rows>
    {users.length ? users.slice(0, SHOWN).map(user => <UserRow key={user.id} id={user.id} detail={detail} />) : <Row title={t('ux.contract.users.none')} sub={t('ux.contract.users.noneSub')} />}
    {usersOf(detail.id, detail.config).length > Math.min(SHOWN, users.length) && <Row title={t('ux.contract.users.all', { count: usersOf(detail.id, detail.config).length })} to={detailHref(detail.id, 'users')} />}
  </Rows></Section>;
}
export const MoreBlock = ({ detail, onMore }: { detail: Detail; onMore: () => void }) => <Rows>
  <Row title={t('ux.contract.more')} sub={t('ux.contract.more.sub')} onClick={onMore} />
  <Row icon={FileText} title={t('ux.contract.details')} sub={t('ux.contract.details.sub')} to={detailHref(detail.id, 'details')} />
</Rows>;
