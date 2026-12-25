import { useState } from 'react';
import { t } from '@/i18n';
import { Button } from '@/components/ui/button';
import { Panel, PanelHeader, Spinner } from '@/components/ui/layout';
import type { FieldSchema } from '@/features/authoring/model';
import type { Envelope } from '@/lib/types';
import { MiniHistory } from './MiniHistory';
import { contractFieldLabel, contractTypeId } from './presentation';
import { seriesPoints, useHistoryChanges } from './historyChanges';
import { useHistoryWindow, windowBounds } from './historyWindow';
import { coreFields, technicalValue } from './outputPresentation';

function remembered(contractId: string): string[] {
  try { const value: unknown = JSON.parse(localStorage.getItem(`wuschel.history.open:${contractId}`) ?? '[]'); return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []; }
  catch { return []; }
}

export function ContractHistory({ envelope, fields, stale }: { envelope: Envelope; fields: Record<string, FieldSchema>; stale: boolean }) {
  const [open, setOpen] = useState(() => remembered(envelope.contract_id));
  const [all, setAll] = useState(false);
  const enabled = Object.keys(envelope.fields).some(name => open.includes(name));
  const window = useHistoryWindow();
  const recorded = useHistoryChanges(envelope.contract_id, stale ? null : envelope, { hours: window.hours }, enabled);
  const { since, until } = windowBounds(recorded.changes?.until, window.hours, Date.parse(envelope.published_at));
  const toggle = (name: string) => {
    const next = open.includes(name) ? open.filter(item => item !== name) : [...open, name];
    setOpen(next);
    try { localStorage.setItem(`wuschel.history.open:${envelope.contract_id}`, JSON.stringify(next)); } catch { /* Optional preference, no history or values are stored. */ }
  };
  const names = Object.keys(envelope.fields).filter(name => fields[name]?.technical !== true && !technicalValue(name, envelope.fields[name]));
  const core = coreFields(contractTypeId(envelope), names);
  const visible = all ? names : names.filter(name => core.includes(name) || open.includes(name));
  return <Panel><PanelHeader title={t('alpha7.contract.history')} description={t('alpha7.contract.historyScope')} /><div className="space-y-5 p-5">
    <label className="text-sm">{t('beta5.history.window')} <select value={window.hours} onChange={event => window.select(Number(event.target.value) === 168 ? 168 : 24)}><option value={24}>{t('beta5.history.day')}</option><option value={168}>{t('beta5.history.week')}</option></select></label>
    {names.length > core.length && <div className="flex flex-wrap items-center gap-2"><Button aria-pressed={all} onClick={() => setAll(value => !value)}>{t(all ? 'history.core' : 'history.more')}</Button>{!all && <p className="text-sm text-muted">{t('history.coreHint')}</p>}</div>}
    {visible.map(name => <section key={name} className="space-y-3">
      <h3><Button aria-expanded={open.includes(name)} onClick={() => toggle(name)}>{t('b22.history.toggle', { name: contractFieldLabel(contractTypeId(envelope), name) })}</Button></h3>
      {open.includes(name) && <><Button size="sm" disabled={recorded.fetching} onClick={recorded.retry}>{t('b22.history.reload')}</Button>
        {recorded.pending ? <Spinner /> : !recorded.changes ? <p role="alert" className="text-sm text-bad">{t('alpha7.contract.historyUnavailable')}</p> : <MiniHistory name={name} contractTypeId={contractTypeId(envelope)} schema={fields[name]} since={since} until={until} now={until} stale={stale} current={stale ? undefined : envelope.fields[name]} points={seriesPoints(recorded.changes, name)} />}
      </>}
    </section>)}
  </div></Panel>;
}
