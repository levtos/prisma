import { sentence } from '@/features/ask/words';
import { hasTranslation, t } from '@/i18n';
import { PLATFORM_VALUES } from '@/lib/platform-values';

/** The name of a part of the day, also of older templates; a value of your own template may have none. */
export function phaseName(phase: string): string {
  const key = `dayphase.phase.${phase}`;
  // A capital letter or a space is a name a person wrote, for example in an own blueprint.
  if (/^\p{Lu}|\s/u.test(phase)) return phase;
  return hasTranslation(key) ? t(key) : PLATFORM_VALUES[phase] ? sentence(PLATFORM_VALUES[phase]) : t('b22.values.missing');
}
