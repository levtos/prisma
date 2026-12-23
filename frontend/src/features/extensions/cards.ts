import { Ban, Check, CircleHelp, CircleX, Clock, Lock, type LucideIcon } from 'lucide-react';
import { t } from '@/i18n';
import { contractName } from './EffectsView';
import { accessName, cardKind, cardNames, type Card, type CardKind, type Overview } from './server';

/** How a waiting decision reads, shared by its page and the hint on the overview. */
export const CARD_ICON: Record<CardKind, LucideIcon> = { locked: Ban, failed: CircleX, gaps: CircleHelp, protected: Lock, limit: Clock, ready: Check };

/** What is to happen, in one sentence: which blueprint, which edition, for whom. */
export function intent(card: Card): string {
  if (card.remove) return t('ux.decide.intent.remove', { names: card.remove.map(id => contractName(card, id)).join(', ') });
  const version = Number(card.target.split('@')[1]);
  const names = cardNames(card); const name = card.form.text.name || t('ux.decide.unnamed');
  if (!version) return t('ux.decide.intent.broken', { name });
  return names.length ? t('ux.decide.intent.for', { name, version, names: names.join(', ') }) : t('ux.decide.intent.store', { name, version });
}

export function cardLine(card: Card, overview: Overview): string {
  const kind = cardKind(card, overview.budget);
  const what = kind === 'failed' ? card.failure?.message ?? intent(card) : kind === 'limit' ? t('ux.decide.used', { count: overview.budget.used }) : intent(card);
  return t('ux.decide.line', { access: accessName(card.origin), what });
}
