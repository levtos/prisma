import { useState } from 'react';
import { FileInput } from 'lucide-react';
import { Card, Grid, Row, Rows, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Select } from '@/components/ui/form';
import { downloadText } from '@/features/authoring/importExport';
import { asArray, str } from '@/features/authoring/model';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { flowContract } from '@/features/contracts/detail/sleep';
import { detailHref } from '@/features/contracts/detail/useDetail';
import { t } from '@/i18n';
import { apiText, describeError } from '@/lib/api';
import { isObject } from '@/lib/json';
import { useActiveRevision } from '@/lib/queries';
import { ChangesHead } from './ChangesHead';
import { stateTime } from './words';

type Scope = 'active' | 'draft';

/** The first contract that carries a wake plan; its settings connect the wake signals. */
function wakePlan(config: Parameters<typeof flowContract>[1]): string | null {
  for (const contract of asArray(config?.contracts).filter(isObject)) {
    const id = str(contract.contract_id);
    if (flowContract(id, config)?.contract_id === id) return detailHref(id, undefined, '?tab=config');
  }
  return null;
}

/** Saving and reading files: choose what, look at it, only then write it. */
export default function FilesPage() {
  const active = useActiveRevision();
  const doc = useWorkingDocument();
  const [wanted, setWanted] = useState<Scope>();
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const scope: Scope = wanted ?? (active.data ? 'active' : 'draft');
  const nothing = !active.data && !doc.draft;
  const config = scope === 'draft' ? doc.draft?.config : active.data?.config;
  const count = asArray(config?.contracts).length;
  const wake = wakePlan(active.data?.config);
  const what = scope === 'draft' ? t('ux.changes.files.draft', { name: doc.displayName || t('ux.changes.source') }) : t('ux.changes.files.active');
  const when = stateTime(scope === 'draft' ? doc.draft?.updated_at : active.data?.created_at, Date.now());
  const unsaved = scope === 'draft' && !!doc.dirty;
  const save = async () => {
    setBusy(true); setError('');
    try {
      const data = await apiText('portable/export', { method: 'POST', body: {
        expected_active_revision: active.data?.revision ?? 0,
        ...(scope === 'draft' && doc.draft ? { draft_id: doc.draft.draft_id, draft_version: doc.draft.draft_version } : {}),
      } });
      downloadText(`prisma-${new Date().toISOString().slice(0, 10)}.json`, data);
      setChecking(false);
    } catch (failure) { setError(describeError(failure)); } finally { setBusy(false); }
  };
  return <>
    <ChangesHead current="files" />
    <Grid>
      <Stack>
        <Card>
          <h2 className="ux-h2">{t('ux.changes.files.what')}</h2>
          <Field label={t('ux.changes.files.choice')}>{props =>
            <Select {...props} value={scope} onChange={event => setWanted(event.target.value as Scope)}>
              <option value="active" disabled={!active.data}>{t('ux.changes.files.active')}</option>
              <option value="draft" disabled={!doc.draft}>{t('ux.changes.files.openDraft')}</option>
            </Select>}</Field>
          <div><Button variant="primary" disabled={nothing} disabledReason={t('ux.changes.files.nothing')}
            onClick={() => { setError(''); setChecking(true); }}>{t('ux.changes.files.check')}</Button></div>
        </Card>
      </Stack>
      <Stack>
        <Rows>
          <Row icon={FileInput} title={t('ux.changes.files.read')} sub={t('ux.changes.files.read.sub')} to="/import-export/read" />
          <Row title={t('ux.changes.files.sync')} to="/catalog-care/title-sync" />
          <Row title={t('ux.changes.files.wake')} {...(wake ? { to: wake } : { sub: t('ux.changes.files.noWake') })} />
        </Rows>
      </Stack>
    </Grid>
    <Dialog open={checking} onOpenChange={open => { if (!busy) setChecking(open); }} title={t('ux.changes.files.check')} footer={<>
      <Button disabled={busy} onClick={() => setChecking(false)}>{t('common.cancel')}</Button>
      <Button variant="primary" disabled={busy || unsaved} disabledReason={unsaved ? t('alpha10.transfer.savedOnly') : undefined}
        onClick={() => void save()}>{t('ux.changes.files.save')}</Button>
    </>}>
      <Rows><Row title={what} sub={t(count === 1 ? 'ux.changes.files.whenOne' : 'ux.changes.files.when', { when, count })} /></Rows>
      <p className="ux-small mt-3">{t('ux.changes.files.without')}</p>
      {error && <p role="alert" className="mt-3 text-sm">{error}</p>}
    </Dialog>
  </>;
}
