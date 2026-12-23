import { ArrowDown, ArrowDownUp, ArrowUp } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { StateCard } from '@/components/StateCard';
import { Actions, ButtonLink, Card, PageHead, Row, Rows, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { useEditorBase } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { useSave } from '@/features/authoring/useSave';
import { detailHref, type Detail } from '@/features/contracts/detail/useDetail';
import { t } from '@/i18n';
import { orderedRules, reorder, ruleEffect, withSettings, type RuleRow, type Wake } from './model';

/** Which of the own rules is asked first when several fit the same day. */
export function OrderPage({ detail, wake }: { detail: Detail; wake: Wake }) {
  const base = useEditorBase(); const navigate = useNavigate(); const back = detailHref(detail.id, 'rules');
  const rules = orderedRules(wake).filter(rule => rule.own); const saved = rules.map(rule => rule.id);
  const [order, setOrder] = useState(saved); const [said, setSaid] = useState('');
  const rows = order.map(id => rules.find(rule => rule.id === id)).filter((rule): rule is RuleRow => !!rule);
  const guard = useEditorGuard(order.join('|') !== saved.join('|'), () => void navigate(back), false, () => undefined); const { review, dialog } = useSave(() => guard.finish());
  const first = rows.find(rule => rule.enabled); const outcome = (rule: RuleRow | undefined) => !rule ? t('ux.wake.order.noneOn') : t(rule.skip ? 'ux.wake.order.skip' : 'ux.wake.order.at', { name: rule.name, time: rule.time });
  const next = reorder(wake, order);
  const move = (id: string, to: number) => { const list = order.filter(item => item !== id); list.splice(to, 0, id); setOrder(list); const rule = rules.find(item => item.id === id)!; setSaid(t('ux.arrange.said', { name: rule.name, position: to + 1, count: list.length })); };
  const names = (list: RuleRow[]) => list.length === 2 ? t('ux.wake.order.before', { first: list[0]!.name, second: list[1]!.name }) : list.map(rule => rule.name).join(', ');
  const check = () => review(order.join('|') === saved.join('|') ? { base, config: base, title: t('ux.wake.order.review') }
    : { base, config: withSettings(base, wake, { rules: next! }), title: t('ux.wake.order.review'), lines: [{ label: t('ux.diff.fromTo', { before: names(rules), after: names(rows) }), text: outcome(first) }] });
  return <>
    <PageHead title={t('ux.wake.order')} sub={t(rules.length === 2 ? 'ux.wake.order.sub2' : 'ux.wake.order.sub')} />
    {rules.length < 2 ? <StateCard title={t('ux.wake.order.few')} text={t('ux.wake.order.few.text')}><ButtonLink to={back}>{t('ux.wake.edit')}</ButtonLink></StateCard> : <Stack>
      <Card>
        <Rows>{rows.map((rule, index) => <Row key={rule.id} title={[index + 1, rule.name].join(' · ')} sub={rule.enabled ? ruleEffect(rule) : t('ux.wake.order.off')} aside={rows.length > 2 ? <span className="flex">
          <button type="button" className="ux-icon-button disabled:opacity-40" disabled={index === 0} aria-label={t('ux.arrange.up', { name: rule.name })} onClick={() => move(rule.id, index - 1)}><ArrowUp size={18} aria-hidden="true" /></button>
          <button type="button" className="ux-icon-button disabled:opacity-40" disabled={index === rows.length - 1} aria-label={t('ux.arrange.down', { name: rule.name })} onClick={() => move(rule.id, index + 1)}><ArrowDown size={18} aria-hidden="true" /></button></span> : undefined} />)}</Rows>
        {rows.length === 2 && <div><Button onClick={() => setOrder([order[1]!, order[0]!])}><ArrowDownUp size={18} aria-hidden="true" />{t('ux.wake.order.swap')}</Button></div>}
        <p role="status" className="text-accent">{outcome(first)}</p>
        <p role="status" className="sr-only">{said}</p>
        {!next && <p role="alert" className="text-warn">{t('ux.wake.order.numbers')}</p>}
      </Card>
      <Actions><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button><Button variant="primary" disabled={!next} disabledReason={next ? undefined : t('ux.wake.order.numbers')} onClick={check}>{t('ux.wake.order.check')}</Button></Actions>
    </Stack>}
    {dialog}{guard.confirmation}
  </>;
}
