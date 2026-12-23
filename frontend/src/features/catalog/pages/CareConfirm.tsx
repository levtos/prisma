import { ConfirmDialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { t } from '@/i18n';
import type { useCare } from './data';

/** The checked change in plain numbers; nothing is stored before this answer. */
export function CareConfirm({ care, onSaved }: { care: ReturnType<typeof useCare>; onSaved?: () => void }) {
  const impact = care.checked?.impact;
  return <>
    {care.error && <Notice tone="bad">{care.error}</Notice>}
    {care.saved && <Notice tone="ok">{t('a2.edit.catalogSaved')}</Notice>}
    <ConfirmDialog open={!!care.checked} onOpenChange={open => !open && care.reset()} title={t('ux.catalog.save.ask')}
      description={impact ? <>{t('ux.catalog.save.effect', { entries: impact.affected_keys, contracts: impact.affected_contracts })}{care.checked!.body.confirm_class_change && <> {t('ux.catalog.save.classChange')}</>}</> : ''}
      confirmLabel={t('ux.catalog.save.confirm')} onConfirm={() => void care.save().then(done => { if (done) onSaved?.(); })} />
  </>;
}
