import { Info } from 'lucide-react';
import { ButtonLink, Card, IconBox } from '@/components/ui/blocks';
import { t } from '@/i18n';
import { accessName, selfSwitching } from './server';
import { useWaitingCards } from './useWaiting';

/** A change the artificial intelligence may carry out without you: said before it happens. */
export function SelfSwitching() {
  const overview = useWaitingCards();
  if (!overview) return null;
  return <>{overview.pending.filter(card => selfSwitching(card, overview)).map(card => <Card key={card.pending_id}>
    <div className="flex items-center gap-3"><IconBox icon={Info} /><h2 className="ux-h3">{t('ux.decide.free.title')}</h2></div>
    <p>{t('ux.decide.free.text', { access: accessName(card.origin) })}</p>
    <p className="ux-small">{t('ux.decide.free.note')}</p>
    <div><ButtonLink primary to={`/changes/waiting/${card.pending_id}`}>{t('ux.decide.free.look')}</ButtonLink></div>
  </Card>)}</>;
}
