import { sentence } from '@/features/ask/words';
import { hasTranslation, t } from '@/i18n';
import { PLATFORM_VALUES } from '@/lib/platform-values';

/** The name of a part of the day, also of older templates; a value of your own template may have none. */
export function phaseName(phase: string): string {
  const key = `dayphase.phase.${phase}`;
  return hasTranslation(key) ? t(key) : PLATFORM_VALUES[phase] ? sentence(PLATFORM_VALUES[phase]) : t('b22.values.missing');
}
