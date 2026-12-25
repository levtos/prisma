import { useState } from 'react';
import { DurationField } from '@/components/SecondsField';
import { TextButton } from '@/components/ui/blocks';
import { Field, Select } from '@/components/ui/form';
import { t } from '@/i18n';
import { durationText } from '@/lib/duration';

const MINUTE = 60; const HOUR = 3600;
const CHOICES = [MINUTE, 3 * MINUTE, 5 * MINUTE, 15 * MINUTE, 30 * MINUTE, HOUR, 2 * HOUR];
export const MAX_HOLD = 24 * HOUR;

/** Times that proved right for things that pause while they are still in use. Only a proposal, nothing is set by itself. */
export function suggestedHold(typeId: string, name: string): number | null {
  if (typeId === 'climate.shower_active' || /dusche|duschen/i.test(name)) return 3 * MINUTE;
  return /kaffee|espresso/i.test(name) ? 2 * HOUR : null;
}

/** How long a yes stays after the last signal. The first signal always counts at once. */
export function HoldField({ value, onChange, suggested }: { value: number | null; onChange: (value: number | null) => void; suggested: number | null }) {
  const [own, setOwn] = useState(value !== null && !CHOICES.includes(value));
  return <div className="grid gap-1.5">
    <Field label={t('ux.hold.label')} hint={t(value === null ? 'ux.hold.none.help' : 'ux.hold.help', { span: value === null ? '' : durationText(value) })}>{props => <Select {...props} value={own ? 'own' : String(value ?? '')}
      onChange={event => { const next = event.target.value; setOwn(next === 'own'); onChange(next === 'own' ? value ?? suggested ?? 5 * MINUTE : next ? Number(next) : null); }}>
      <option value="">{t('ux.hold.none')}</option>
      {CHOICES.map(seconds => <option key={seconds} value={seconds}>{durationText(seconds)}</option>)}
      <option value="own">{t('ux.hold.own')}</option>
    </Select>}</Field>
    {own && <DurationField label={t('ux.hold.ownLabel')} value={value ?? 5 * MINUTE} min={1} max={MAX_HOLD} integerSeconds onChange={onChange} />}
    {suggested !== null && value !== suggested && <p className="ux-small">{t('ux.hold.suggested', { span: durationText(suggested) })} <TextButton onClick={() => { setOwn(!CHOICES.includes(suggested)); onChange(suggested); }}>{t('ux.hold.take')}</TextButton></p>}
  </div>;
}
