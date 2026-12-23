import { useState } from 'react';
import { Plus } from 'lucide-react';
import { useNavigate } from 'react-router';
import { Rows, Row } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { t } from '@/i18n';
import { useActiveRevision } from '@/lib/queries';
import { CalendarSourceDialog } from '../CalendarSourceDialog';
import { DeviceWizard } from '../DeviceWizard';
import { ManualSourceDialog } from '../ManualSourceDialog';

type Way = 'choose' | 'device' | 'calendar' | 'manual';

/** "Hinzufügen": the four ways of the template; calendar and own values need no device. */
export function AddSource({ open: initial }: { open?: Way } = {}) {
  const [way, setWay] = useState<Way | null>(initial ?? null);
  const doc = useWorkingDocument(); const active = useActiveRevision(); const navigate = useNavigate();
  const close = () => setWay(null);
  const added = (index: number) => { close(); void navigate(`/sources/devices?tab=sources&item=${index}`); };
  const withoutDevice = () => { close(); void navigate('/sources/devices?new=1'); };
  return <>
    <Button variant="primary" disabled={doc.starting || doc.saving || !active.isSuccess} onClick={() => setWay('choose')}><Plus size={18} aria-hidden="true" />{t('ux.sources.add')}</Button>
    <Dialog open={way === 'choose'} onOpenChange={open => !open && close()} title={t('ux.sources.add.title')}>
      <Rows>
        <Row title={t('ux.sources.add.device')} onClick={() => setWay('device')} />
        <Row title={t('ux.sources.add.calendar')} onClick={() => setWay('calendar')} />
        <Row title={t('ux.sources.add.manual')} onClick={() => setWay('manual')} />
        <Row title={t('ux.sources.add.none')} onClick={withoutDevice} />
      </Rows>
    </Dialog>
    <DeviceWizard open={way === 'device'} onOpenChange={open => !open && close()}
      manualOption={leave => <><Button onClick={() => leave(() => setWay('manual'))}>{t('alpha9.manual.title')}</Button><Button onClick={() => leave(() => setWay('calendar'))}>{t('alpha9.calendar.add')}</Button><Button onClick={() => leave(withoutDevice)}>{t('alpha7.device.withoutDevice')}</Button></>}
      onAdded={result => { close(); void navigate(sourceHref(result.sourceId!)); }} />
    <ManualSourceDialog open={way === 'manual'} onOpenChange={open => !open && close()} onAdded={added} />
    <CalendarSourceDialog open={way === 'calendar'} onOpenChange={open => !open && close()} onAdded={added} />
  </>;
}
