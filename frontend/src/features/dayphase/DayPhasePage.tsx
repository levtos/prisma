import { PageHeader, Notice } from '@/components/ui/layout';
import { t } from '@/i18n';

export default function DayPhasePage() {
  return <><PageHeader title={t('nav.dayPhase')} /><Notice>{t('dayphase.soon')}</Notice></>;
}
