import { Check, ListChecks, Radio, type LucideIcon } from 'lucide-react';
import { openMembers } from '@/features/ask/ask';
import { definitionOf, ruleText } from '@/features/ask/why';
import { theThing, sentence } from '@/features/ask/words';
import { str } from '@/features/authoring/model';
import { problemAdvice } from '@/features/overview/overviewModel';
import { assumedHref } from '@/features/sources/pages/assumed';
import { t } from '@/i18n';
import { typeName } from '@/features/ask/shipped';
import { durationText } from '@/lib/duration';
import { clockOf, whenText } from '@/lib/when';
import { groupedInputs, type ContractSource } from '../presentation';
import { inputText } from '../inputPresentation';
import { detailHref, type Detail } from './useDetail';

export interface Step { icon: LucideIcon; title: string; sub?: string; to?: string }
const SHOWN = 4;
export const zoneKind = (detail: Detail): 'window' | 'door' | 'any' => /fenster/i.test(detail.asked.name) && !/tür/i.test(detail.asked.name) ? 'window' : /tür/i.test(detail.asked.name) && !/fenster/i.test(detail.asked.name) ? 'door' : 'any';
/** "Ja, in der Küche" is a yes; other answers stay whole. */
export const shortAnswer = (answer: string) => /^(Ja|Nein)\b/.exec(answer)?.[0] ?? answer;
const moment = (at: string | null | undefined, now: number) => at ? sentence(whenText(at, now)) : undefined;

export function reportOf(input: ContractSource, detail: Detail): Step {
  const field = detail.inputs[input.inputName]; const sub = moment(field?.since_at ?? field?.measured_at, detail.now);
  if (input.kind === 'source' && detail.refused.has(input.id)) return { icon: Radio, title: sentence(t('ux.assumed.only', { name: theThing(input.name) })), sub: t('ux.assumed.decide'), to: assumedHref(input.id) };
  // Not asked yet, or no answer about it: that says nothing about the source itself.
  if (!field) return { icon: Radio, title: t('ux.contract.uses', { name: input.name }), to: input.href };
  if (!['valid', 'held'].includes(field.status) || field.value === null) return { icon: Radio, title: sentence(t('ux.contract.silent', { name: input.kind === 'source' ? theThing(input.name) : `„${input.name}“` })), to: input.href, sub };
  const value = inputText(input, field, detail.envelope, detail.config);
  return { icon: Radio, to: input.href, sub, title: input.kind === 'source' ? sentence(t('ux.why.reports', { name: theThing(input.name), value })) : t('ux.contract.says', { name: input.name, value }) };
}

/** The way from the reports over the rule to the answer, each step only from what the server said. */
export function whySteps(detail: Detail): Step[] {
  const { asked, contract, envelope, config } = detail; const typeId = asked.typeId; const steps: Step[] = [];
  const rules = detailHref(detail.id, undefined, '?tab=config');
  if (typeId === 'opening_zone.facts') {
    const members = openMembers(contract, { config, live: detail.live }); const open = members.filter(member => member.value === 'open' || member.value === 'tilted');
    for (const member of open.slice(0, SHOWN)) {
      const source = member.id === open[0]!.id ? detail.reporter : null; const at = member.field?.since_at;
      steps.push({ icon: Radio, title: sentence(t('ux.why.reports', { name: source ? theThing(source.name) : theThing(member.name), value: t(`ux.ask.opening.state.${member.value!}`).toLocaleLowerCase('de') })), sub: at ? t('ux.contract.at', { time: clockOf(at) }) : undefined, to: source?.href ?? detailHref(member.id) });
    }
    if (!open.length && asked.known && members.length && members.every(member => member.value === 'closed')) steps.push({ icon: Radio, title: members.length === 1 ? t('ux.contract.allClosedOne') : t('ux.contract.allClosed', { count: members.length }) });
    if (!open.length && !asked.known) for (const member of members.filter(row => !row.value)) steps.push({ icon: Radio, title: t('ux.contract.silent', { name: `„${member.name}“` }), to: detailHref(member.id) });
    steps.push({ icon: ListChecks, title: t(`ux.contract.rule.${zoneKind(detail)}`), sub: t('ux.contract.rule.sub'), to: rules });
  } else {
    const groups = groupedInputs(detail.sources);
    for (const input of groups.slice(0, groups.length > SHOWN ? SHOWN - 1 : SHOWN)) steps.push(reportOf(input, detail));
    const rest = groups.length - SHOWN + 1;
    if (groups.length > SHOWN) steps.push({ icon: Radio, title: t('ux.contract.moreInputs', { count: rest }), to: detailHref(detail.id, 'details') });
    const text = ruleText(config, contract); const name = typeName(typeId, str(definitionOf(config, contract).display_name) || detail.entry?.displayName || '');
    if (typeId === 'opening.single_contact') steps.push({ icon: ListChecks, title: t('ux.contract.rule.contact'), sub: t('ux.contract.rule.sub'), to: rules });
    else if (text || name) steps.push({ icon: ListChecks, title: text || t('ux.contract.rule.template', { name }), sub: t('ux.contract.rule.sub'), to: rules });
  }
  if (typeof contract.hold_s === 'number') steps.push({ icon: ListChecks, title: t('ux.hold.why', { span: durationText(contract.hold_s) }), sub: t('ux.contract.rule.sub'), to: rules });
  const reasons = Object.values(envelope?.fields ?? {}).flatMap(field => field.reasons);
  if (!asked.known && asked.applies && reasons.length) { const advice = problemAdvice(reasons, config, detail.id, detail.refused); if (advice && !steps.some(step => step.to === advice.to)) steps.push({ icon: ListChecks, title: advice.text, to: advice.to, sub: advice.action }); }
  steps.push({ icon: Check, title: asked.known || !asked.applies ? t('ux.contract.so', { answer: shortAnswer(asked.answer) }) : t('ux.contract.soUnknown') });
  return steps;
}
export function whyTitle(detail: Detail): string {
  const { asked } = detail;
  if (!asked.known && asked.applies) return t('ux.contract.why.unknown');
  if (asked.typeId === 'opening_zone.facts' && zoneKind(detail) === 'window' && detail.envelope?.fields.any_open?.value === true) return t('ux.contract.why.open');
  return t('ux.contract.why.answer', { answer: asked.answer });
}
