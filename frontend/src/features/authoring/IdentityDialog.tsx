import { pluginIdsKey } from '@/features/contracts/pluginIds';
import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { FieldControl } from '@/components/field/FieldControl';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import { t } from '@/i18n';
import { ID_HINT } from '@/lib/identifiers';
import { api, ApiError } from '@/lib/api';
import { useActiveExport } from '@/lib/queries';
import { uuid } from '@/lib/uuid';
import { identityEffects } from './identity';

type Preview = { preview_id: string; old: string; new: string; users: string[]; keeps_projection: boolean };
const kinds: Record<string, string> = { contracts: 'contract', sources: 'source', bindings: 'binding', dependencies: 'dependency', definitions: 'definition' };

export function IdentityDialog({ open, onClose, collection, idKey, id }: { open: boolean; onClose: () => void; collection: string; idKey: string; id: string }) {
  const config = useActiveExport().data;
  const client = useQueryClient();
  const path = `registry/objects/${kinds[collection]}/${encodeURIComponent(id)}/identity`;
  const queryKey = ['object-identity', collection, id];
  const current = useQuery({ queryKey, queryFn: ({ signal }) => api<{ identifier: string }>(path, { signal }), enabled: open && Boolean(kinds[collection]) });
  const [next, setNext] = useState('');
  const [touched, setTouched] = useState(false);
  const [preview, setPreview] = useState<(Preview & { requestId: string }) | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const old = current.data?.identifier ?? id;
  const effects = identityEffects(config, collection, idKey, id, next, old);
  const errors = touched && effects.problem ? [{ code: effects.problem, message: t(`identity.error.${effects.problem}`) }] : [];
  const close = () => {
    setNext(''); setTouched(false); setPreview(null); setFailed(false); onClose();
  };
  const apply = async () => {
    if (busy || effects.problem || !current.data) return;
    setBusy(true); setFailed(false);
    try {
      if (!preview) {
        const result = await api<Preview>(`${path}/preview`, { method: 'POST', body: { identifier: next.trim() } });
        setPreview({ ...result, requestId: uuid() });
      } else {
        const result = await api<{ identifier: string }>(`${path}/save`, { method: 'POST', body: { preview_id: preview.preview_id, request_id: preview.requestId } });
        if (collection === 'contracts') void client.invalidateQueries({ queryKey: pluginIdsKey });
        client.setQueryData(queryKey, result);
        close();
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 409) {
        setPreview(null);
        void current.refetch();
      }
      setFailed(true);
    }
    finally { setBusy(false); }
  };
  const users = preview?.users ?? effects.users;
  return <Dialog open={open} onOpenChange={value => !value && !busy && close()} title={t('identity.title')} description={t('identity.intro')}
    footer={<><Button disabled={busy} onClick={close}>{t('common.cancel')}</Button><Button variant="primary" aria-disabled={busy} disabled={Boolean(effects.problem) || !current.data} onClick={() => void apply()}>{t(preview ? 'identity.action' : 'identity.preview')}</Button></>}>
    <div className="space-y-4">
      <FieldControl model={{ name: 'identity', kind: 'text', label: t('identity.field'), help: `${t('identity.field.current', { identifier: old })} ${ID_HINT}`, required: true }} value={next} errors={errors} disabled={busy} onChange={value => { setNext(String(value)); setTouched(true); setPreview(null); setFailed(false); }} />
      {!effects.problem && <section aria-labelledby="identity-effects" className="space-y-2 text-sm">
        <h3 id="identity-effects" className="font-semibold">{t('identity.effects')}</h3>
        <ul className="list-disc space-y-1 pl-5">
          <li>{users.length ? t('identity.effect.users', { names: users.join(', ') }) : t('identity.effect.noUsers')}</li>
          <li>{t('identity.effect.history')}</li>
          {(preview?.keeps_projection ?? effects.keepsProjection) && <li>{t('identity.effect.projection')}</li>}
          <li>{t('identity.effect.log', { old: preview?.old ?? old, new: next.trim() })}</li>
        </ul>
      </section>}
      {(failed || current.isError) && <Notice>{t('identity.failed')}</Notice>}
    </div>
  </Dialog>;
}
