import { useState } from 'react';
import { Link } from 'react-router';
import { Actions, ButtonLink, Card, IconBox, Row, Rows } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { t } from '@/i18n';
import { affectedText, type NeedItem } from './attention';

const SHOWN = 3;

function NeedCard({ item }: { item: NeedItem }) {
  const [why, setWhy] = useState(false);
  return <Card note>
    <div className="flex items-center gap-3"><IconBox icon={item.icon} /><h2 className="ux-h3">{item.title}</h2></div>
    <p>{item.text}</p>
    {item.affects.length > 0 && <p className="ux-small">{affectedText(item.affects)}</p>}
    <Actions><ButtonLink primary to={item.action.to}>{item.action.label}</ButtonLink>{item.why && <Button onClick={() => setWhy(true)}>{t('dayphase.why')}</Button>}</Actions>
    {item.why && <Dialog open={why} onOpenChange={setWhy} title={item.why.title} footer={<ButtonLink primary to={item.action.to}>{item.action.label}</ButtonLink>}>
      <Rows>{item.why.steps.map((step, index) => <Row key={index} title={step.title} sub={step.sub} />)}</Rows>
    </Dialog>}
  </Card>;
}

/**
 * "Eine Sache braucht dich": one card per cause. Decisions that wait for the
 * person (package 6, #309) go in as `waiting`; they stand first and count.
 */
export function NeedsYou({ items, waiting = [] }: { items: NeedItem[]; waiting?: NeedItem[] }) {
  const all = [...waiting, ...items];
  if (!all.length) return null;
  return <section aria-label={t('ux.need.section')} className="ux-stack">
    {all.slice(0, SHOWN).map(item => <NeedCard key={item.id} item={item} />)}
    {all.length > SHOWN && <Link className="ux-text" to="/attention">{t('ux.need.all', { count: all.length })}</Link>}
  </section>;
}
