import { SettingsView } from '@/features/contracts/detail/SettingsView';
import type { Detail } from '@/features/contracts/detail/useDetail';
import { StateCard } from '@/components/StateCard';
import { PageHead } from '@/components/ui/blocks';
import { t } from '@/i18n';
import { ExceptionPage } from './ExceptionPage';
import { wakeOf } from './model';
import { OrderPage } from './OrderPage';
import { RulesPage } from './RulesPage';
import { SignalsPage } from './SignalsPage';

/** The pages of the wake plan; the order of the rules belongs to the rules. */
export const WAKE_PARTS = { rules: RulesPage, order: OrderPage, day: ExceptionPage, signals: SignalsPage, general: null } as const;

export function WakePart({ part, detail, onMore, onExact }: { part: keyof typeof WAKE_PARTS; detail: Detail; onMore: () => void; onExact: () => void }) {
  const wake = wakeOf(detail); const Page = WAKE_PARTS[part];
  if (!wake) return <><PageHead title={t('ux.wake.title')} /><StateCard title={t('ux.wake.noPlan')} text={t('ux.wake.noPlan.text')} /></>;
  return Page ? <Page detail={detail} wake={wake} /> : <><PageHead title={t('ux.contract.settings')} sub={t('ux.contract.named', { name: detail.asked.name })} /><SettingsView detail={detail} onMore={onMore} onExact={onExact} /></>;
}
