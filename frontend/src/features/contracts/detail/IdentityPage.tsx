import { pluginIdsKey } from '@/features/contracts/pluginIds';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Card, Grid, PageHead, Row, Rows, Section } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Input } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { identityEffects } from '@/features/authoring/identity';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { t } from '@/i18n';
import { api, ApiError } from '@/lib/api';
import { ID_LIMIT } from '@/lib/identifiers';
import { confirmSaved } from '@/lib/saved';
import { uuid } from '@/lib/uuid';
import { nameList } from './names';
import { detailHref, type Detail } from './useDetail';

interface Preview { preview_id: string; old: string; new: string; users: string[]; keeps_projection: boolean }

/** The name other programs use. The old one keeps working, so nothing breaks. */
export function IdentityPage({ detail }: { detail: Detail }) {
  const client = useQueryClient(); const navigate = useNavigate(); const path = `registry/objects/contract/${encodeURIComponent(detail.id)}/identity`; const queryKey = ['object-identity', 'contracts', detail.id];
  const current = useQuery({ queryKey, queryFn: ({ signal }) => api<{ identifier: string }>(path, { signal }) });
  const past = useQuery({ queryKey: [...queryKey, 'names'], queryFn: ({ signal }) => api<{ names: string[] }>(`${path}/names`, { signal }), retry: false });
  const [next, setNext] = useState(''); const [tried, setTried] = useState(false); const [preview, setPreview] = useState<(Preview & { requestId: string }) | null>(null);
  const [busy, setBusy] = useState(false); const [failed, setFailed] = useState(false);
  const old = current.data?.identifier ?? detail.id; const effects = identityEffects(detail.config, 'contracts', 'contract_id', detail.id, next, old);
  const guard = useEditorGuard(next !== '', () => void navigate(detailHref(detail.id)), busy, () => undefined);
  const check = async () => {
    setTried(true); if (effects.problem || busy || !current.data) return;
    setBusy(true); setFailed(false);
    try { setPreview({ ...await api<Preview>(`${path}/preview`, { method: 'POST', body: { identifier: next.trim() } }), requestId: uuid() }); } catch { setFailed(true); } finally { setBusy(false); }
  };
  const save = async () => {
    if (!preview || busy) return; setBusy(true); setFailed(false);
    try {
      client.setQueryData(queryKey, await api(`${path}/save`, { method: 'POST', body: { preview_id: preview.preview_id, request_id: preview.requestId } }));
      void client.invalidateQueries({ queryKey: pluginIdsKey });
      void client.invalidateQueries({ queryKey: [...queryKey, 'names'] }); setPreview(null); setNext(''); setTried(false); confirmSaved();
    } catch (failure) { setFailed(true); if (failure instanceof ApiError && failure.status === 409) { setPreview(null); void current.refetch(); } } finally { setBusy(false); }
  };
  return <>
    <PageHead title={t('ux.name.title')} sub={t('ux.name.sub')} />
    <Grid>
      <Card>
        <Field label={t('ux.name.field')} hint={t('ux.name.allowed')} errors={(tried || next) && effects.problem ? [{ code: effects.problem, message: t(`identity.error.${effects.problem}`) }] : []}>{props => <Input {...props} maxLength={ID_LIMIT} value={next} autoCapitalize="none" spellCheck={false} onChange={event => setNext(event.target.value)} />}</Field>
        <p className="ux-small">{t('ux.name.keep')}</p>
        {failed && !preview && <Notice tone="bad">{t('ux.name.failed')}</Notice>}
        <div className="ux-actions"><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button>{/* Not disabled while asking: a disabled button would lose the focus it gets back from the dialog. */}<Button variant="primary" aria-busy={busy || undefined} disabled={!current.data} onClick={() => void check()}>{t('ux.name.check')}</Button></div>
      </Card>
      <Section title={t('ux.name.past')}>{current.isPending ? <Card><Spinner /></Card> : <Rows>
        <Row title={old} sub={t('ux.name.current')} />
        {past.data?.names.map(name => <Row key={name} title={name} sub={t('ux.name.old')} />)}
        {past.isSuccess && !past.data.names.length && <Row title={t('ux.name.past.none')} />}
      </Rows>}</Section>
    </Grid>
    {preview && <Dialog open onOpenChange={open => !open && !busy && setPreview(null)} title={t('ux.name.dialog')} footer={<><Button disabled={busy} onClick={() => setPreview(null)}>{t('ux.save.back')}</Button><Button variant="primary" disabled={busy} onClick={() => void save()}>{t('ux.name.now')}</Button></>}>
      <div className="space-y-3"><Rows><Row title={t('ux.name.line', { old: preview.old, new: preview.new })} sub={preview.users.length ? t(preview.users.length === 1 ? 'ux.name.users.one' : 'ux.name.users.many', { names: nameList(preview.users) }) : t('ux.name.users.none')} /></Rows>
        {preview.keeps_projection && <p className="ux-small">{t('ux.name.projection')}</p>}{failed && <Notice tone="bad">{t('ux.name.failed')}</Notice>}</div>
    </Dialog>}
    {guard.confirmation}
  </>;
}
