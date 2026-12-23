import { useQuery } from '@tanstack/react-query';
import type { NeedItem } from '@/features/attention/attention';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { cardKind, useOverview, type Overview } from './server';
import { CARD_ICON, cardLine } from './WaitingPage';

export function waitingItems(overview: Overview): NeedItem[] {
  return overview.pending.map(card => {
    const kind = cardKind(card, overview.budget);
    return { id: `waiting:${card.pending_id}`, icon: CARD_ICON[kind], title: t(`ux.decide.row.${kind}`), text: cardLine(card, overview), affects: [],
      action: { to: `/changes/waiting/${card.pending_id}`, label: t('ux.decide.look') } };
  });
}

/**
 * Decisions for the start page. A cheap count first; the cards are only read when
 * one waits. Who may not decide gets an empty list.
 */
export function useWaitingCards(): Overview | undefined {
  const count = useQuery({ queryKey: ['extensions', 'waiting'], queryFn: () => extensions<{ waiting?: number }>('list', { only: 'pending' }), retry: false });
  const open = (count.data?.waiting ?? 0) > 0;
  const overview = useOverview(open);
  return open && overview.data?.pending ? overview.data : undefined;
}
export function useWaiting(): NeedItem[] {
  const overview = useWaitingCards();
  return overview ? waitingItems(overview) : [];
}
