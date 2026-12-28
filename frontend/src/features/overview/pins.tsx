import { ArrowDown, ArrowUp, Pin, PinOff } from 'lucide-react';
import { useState } from 'react';
import { Actions, Row, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Notice } from '@/components/ui/layout';
import type { Asked } from '@/features/ask/ask';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { useHouseholdList } from '@/lib/householdList';

interface PinView { id: string; name: string; contracts: string[] }
/** The one view so far holds for every device; a view per device would be a second entry. */
const EVERY_DEVICE = 'all';

/** Which contracts somebody pinned to the overview, and in what order. Stored in Prisma (#365 point 13). */
export function usePins() {
  const list = useHouseholdList<PinView>('overview_pins');
  const pinned = list.items.find(item => item.id === EVERY_DEVICE)?.contracts ?? [];
  const store = (contracts: string[]) => list.save.mutate({ version: list.version, items: [
    ...list.items.filter(item => item.id !== EVERY_DEVICE),
    ...contracts.length ? [{ id: EVERY_DEVICE, name: EVERY_DEVICE, contracts }] : [],
  ] });
  return { pinned, store, ready: list.ready, loading: !list.ready && !list.failed, busy: !list.ready || list.save.isPending, error: list.save.error };
}

export function PinButton({ id }: { id: string }) {
  const { pinned, store, busy, error } = usePins(); const on = pinned.includes(id);
  return <>
    <Actions><Button disabled={busy} onClick={() => store(on ? pinned.filter(item => item !== id) : [...pinned, id])}>
      {on ? <PinOff size={18} strokeWidth={1.75} aria-hidden="true" /> : <Pin size={18} strokeWidth={1.75} aria-hidden="true" />}{t(on ? 'ux.pins.remove' : 'ux.pins.add')}
    </Button></Actions>
    {error && <Notice tone="bad">{describeError(error)}</Notice>}
  </>;
}

/** Order and removal for what stands under "Gerade bei dir". */
export function PinsDialog({ asked, onClose }: { asked: Asked[]; onClose: () => void }) {
  const { pinned, store, busy, error } = usePins(); const [said, setSaid] = useState('');
  // Contracts that no longer exist leave the list with the next change.
  const shown = pinned.flatMap(id => asked.find(item => item.id === id) ?? []); const ids = shown.map(item => item.id);
  const move = (from: number, to: number) => {
    const next = [...ids]; const [id] = next.splice(from, 1); next.splice(to, 0, id!);
    store(next); setSaid(t('ux.pins.moved', { name: shown[from]!.title, position: to + 1 }));
  };
  return <Dialog open onOpenChange={open => !open && onClose()} title={t('ux.pins.title')} footer={<Button className="w-full justify-center" onClick={onClose}>{t('ux.pins.done')}</Button>}>
    <p className="ux-small">{t('ux.pins.help')}</p>
    <Rows role="list">{shown.map((item, index) => <div role="listitem" key={item.id}><Row title={item.title} sub={item.question ? item.name : undefined} />
      <Actions className="px-3 pb-2">
        <Button variant="ghost" disabled={busy || index === 0} aria-label={t('ux.pins.up', { name: item.title })} onClick={() => move(index, index - 1)}><ArrowUp size={18} strokeWidth={1.75} aria-hidden="true" /></Button>
        <Button variant="ghost" disabled={busy || index === shown.length - 1} aria-label={t('ux.pins.down', { name: item.title })} onClick={() => move(index, index + 1)}><ArrowDown size={18} strokeWidth={1.75} aria-hidden="true" /></Button>
        <Button variant="ghost" disabled={busy} onClick={() => store(ids.filter(id => id !== item.id))}>{t('ux.pins.remove')}</Button>
      </Actions>
    </div>)}</Rows>
    <p className="sr-only" aria-live="polite">{said}</p>
    {error && <Notice tone="bad">{describeError(error)}</Notice>}
  </Dialog>;
}
