import { useState } from 'react';
import { FieldControl } from '@/components/field/FieldControl';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { t } from '@/i18n';
import { ID_HINT } from '@/lib/identifiers';
import { useActiveExport } from '@/lib/queries';
import { identityEffects } from './identity';

/** "Kennung ändern" (#250): shows the follow-up list. The durable switch is package 2, so nothing is saved here. */
export function IdentityDialog({ open, onClose, collection, idKey, id }: { open: boolean; onClose: () => void; collection: string; idKey: string; id: string }) {
  const config = useActiveExport().data;
  const [next, setNext] = useState('');
  const [touched, setTouched] = useState(false);
  const effects = identityEffects(config, collection, idKey, id, next);
  const errors = touched && effects.problem ? [{ code: effects.problem, message: t(`identity.error.${effects.problem}`) }] : [];
  const close = () => { setNext(''); setTouched(false); onClose(); };
  return <Dialog open={open} onOpenChange={value => !value && close()} title={t('identity.title')} description={t('identity.intro')}
    footer={<><Button onClick={close}>{t('common.cancel')}</Button><Button variant="primary" disabled disabledReason={t('identity.deferred')}>{t('identity.action')}</Button></>}>
    <div className="space-y-4">
      <FieldControl model={{ name: 'identity', kind: 'text', label: t('identity.field'), help: `${t('identity.field.help')} ${ID_HINT}`, required: true }} value={next} errors={errors} onChange={value => { setNext(String(value)); setTouched(true); }} />
      {!effects.problem && <section aria-labelledby="identity-effects" className="space-y-2 text-sm">
        <h3 id="identity-effects" className="font-semibold">{t('identity.effects')}</h3>
        <ul className="list-disc space-y-1 pl-5">
          <li>{effects.users.length ? t('identity.effect.users', { names: effects.users.join(', ') }) : t('identity.effect.noUsers')}</li>
          <li>{t('identity.effect.history')}</li>
          {effects.keepsProjection && <li>{t('identity.effect.projection')}</li>}
          <li>{t('identity.effect.log', { old: id, new: next.trim() })}</li>
        </ul>
      </section>}
      <Notice>{t('identity.deferred')}</Notice>
    </div>
  </Dialog>;
}
