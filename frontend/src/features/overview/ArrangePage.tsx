import { draggable, dropTargetForElements } from '@atlaskit/pragmatic-drag-and-drop/element/adapter';
import { ArrowDown, ArrowUp, GripVertical } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useArrangement, type Width } from '@/components/blockOrder';
import { Actions, BackLink, ButtonLink, Card, PageHead, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Select } from '@/components/ui/form';
import { t } from '@/i18n';
import { cn } from '@/lib/utils';
import { OVERVIEW_BLOCKS, OVERVIEW_VIEW } from './blocks';

function OrderRow({ id, index, count, move }: { id: string; index: number; count: number; move: (id: string, to: number) => void }) {
  const row = useRef<HTMLDivElement>(null); const latest = useRef(move); latest.current = move; const [over, setOver] = useState(false);
  const name = t(`ux.arrange.block.${id}`);
  useEffect(() => {
    const element = row.current; if (!element) return;
    const stop = [draggable({ element, getInitialData: () => ({ overviewBlock: id }) }), dropTargetForElements({ element, canDrop: ({ source }) => typeof source.data.overviewBlock === 'string' && source.data.overviewBlock !== id, onDragEnter: () => setOver(true), onDragLeave: () => setOver(false), onDrop: ({ source }) => { setOver(false); latest.current(String(source.data.overviewBlock), index); } })];
    return () => stop.forEach(end => end());
  }, [id, index]);
  return <div ref={row} data-order={id} className={cn('ux-row cursor-grab', over && 'ux-row-selected')}>
    <GripVertical size={18} aria-hidden="true" className="shrink-0 text-muted" /><span className="min-w-0 flex-1">{name}</span>
    <button type="button" className="ux-icon-button disabled:opacity-40" disabled={index === 0} aria-label={t('ux.arrange.up', { name })} onClick={() => move(id, index - 1)}><ArrowUp size={18} aria-hidden="true" /></button>
    <button type="button" className="ux-icon-button disabled:opacity-40" disabled={index === count - 1} aria-label={t('ux.arrange.down', { name })} onClick={() => move(id, index + 1)}><ArrowDown size={18} aria-hidden="true" /></button>
  </div>;
}

/** Order and width of the overview blocks. Every step is kept at once in this browser. */
export default function ArrangePage() {
  const { arrangement, save } = useArrangement(OVERVIEW_VIEW, OVERVIEW_BLOCKS); const [said, setSaid] = useState('');
  const move = (id: string, to: number) => {
    const order = arrangement.order.filter(item => item !== id); order.splice(to, 0, id); save({ ...arrangement, order });
    setSaid(t('ux.arrange.said', { name: t(`ux.arrange.block.${id}`), position: to + 1, count: order.length }));
  };
  return <>
    <BackLink to="/">{t('alpha7.nav.overview')}</BackLink>
    <PageHead title={t('ux.arrange.title')} sub={t('ux.arrange.sub')} />
    <Card>
      <div className="grid gap-3 sm:grid-cols-3">{OVERVIEW_BLOCKS.map(id => <Field key={id} label={t(`ux.arrange.width.${id}`)}>{props => <Select {...props} value={arrangement.width[id]} onChange={event => save({ ...arrangement, width: { ...arrangement.width, [id]: event.target.value as Width } })}>
        <option value="half">{t('ux.arrange.half')}</option><option value="full">{t('ux.arrange.full')}</option></Select>}</Field>)}</div>
      <Rows>{arrangement.order.map((id, index) => <OrderRow key={id} id={id} index={index} count={arrangement.order.length} move={move} />)}</Rows>
      <Actions><Button onClick={() => { save(null); setSaid(t('ux.arrange.resetDone')); }}>{t('ux.arrange.reset')}</Button><ButtonLink primary to="/">{t('ux.arrange.done')}</ButtonLink></Actions>
      <p role="status" className="ux-small min-h-5">{said}</p>
    </Card>
  </>;
}
