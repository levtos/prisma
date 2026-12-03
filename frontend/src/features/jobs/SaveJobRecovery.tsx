import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Notice } from '@/components/ui/layout';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { refreshRevisionViews } from '@/lib/queries';
import { forgetSaveJob, pendingSaveJobs, savedResult, uncertainSave } from '@/lib/save-job';

function SaveReceipt({ id, dismiss }: { id: string; dismiss(): void }) {
  const cache = useQueryClient();
  const [phase, setPhase] = useState('reconnecting');
  const [revision, setRevision] = useState<number>();
  const [failure, setFailure] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const read = async () => {
      try {
        const result = await savedResult<{ revision: number }>(id, setPhase, controller.signal);
        if (controller.signal.aborted) return;
        setRevision(result.revision);
        void refreshRevisionViews(cache, 'both');
      } catch (error) {
        if (controller.signal.aborted) return;
        if (uncertainSave(error)) {
          setPhase('reconnecting');
          timer = setTimeout(() => void read(), 1500);
        } else setFailure(describeError(error));
      }
    };
    void read();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [cache, id]);
  return <Notice tone={failure ? 'bad' : revision === undefined ? 'warn' : 'ok'}>
    <span role="status">{failure || (revision === undefined
      ? t(`work.savePhase.${phase}`) : t('work.saveRevision', { revision }))}</span>
    {(failure || revision !== undefined) && <Button size="sm" onClick={dismiss}>{t('work.dismiss')}</Button>}
  </Notice>;
}

export function SaveJobRecovery() {
  const [ids, setIds] = useState(pendingSaveJobs);
  return ids.map(id => <SaveReceipt key={id} id={id} dismiss={() => {
    forgetSaveJob(id);
    setIds(current => current.filter(item => item !== id));
  }} />);
}
