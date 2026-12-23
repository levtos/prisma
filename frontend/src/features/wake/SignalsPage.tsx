import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { Actions, Card, PageHead } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Select } from '@/components/ui/form';
import { useEditorBase } from '@/features/authoring/DraftEditor';
import { useEditorGuard } from '@/features/authoring/EditorGuard';
import { asArray, asObject, str } from '@/features/authoring/model';
import { patchObject } from '@/features/authoring/ObjectActions';
import { useSave } from '@/features/authoring/useSave';
import { detailHref, type Detail } from '@/features/contracts/detail/useDetail';
import { t } from '@/i18n';
import { isObject } from '@/lib/json';
import { fits, signalsOf, targetOf, type Wake } from './model';
import { contractTitle } from '@/features/contracts/presentation';

const KEYS = ['hot_water', 'floor_door'] as const;
/** Connects shower and door with the plan. Connecting and switching on stay two separate decisions. */
export function SignalsPage({ detail, wake }: { detail: Detail; wake: Wake }) {
  const base = useEditorBase(); const navigate = useNavigate(); const { state } = useLocation(); const file = asObject(asObject(state as never).links);
  const contracts = asArray(base.contracts).filter(isObject); const signals = signalsOf(wake, base);
  const saved = Object.fromEntries(KEYS.map(key => [key, targetOf(signals.find(signal => signal.key === key)?.ref ?? '', base)])) as Record<typeof KEYS[number], string>;
  const [links, setLinks] = useState(() => Object.fromEntries(KEYS.map(key => [key, str(file[key]) || saved[key]])) as typeof saved);
  const nameOf = (id: string) => contractTitle(contracts.find(row => row.contract_id === id), id); const changed = KEYS.filter(key => links[key] !== saved[key]);
  const guard = useEditorGuard(changed.length > 0, () => void navigate(detailHref(detail.id, undefined, '?tab=config')), false, () => undefined); const { review, dialog } = useSave(() => guard.finish());
  const check = () => {
    if (!changed.length) { review({ base, config: base }); return; }
    const inputs = [...asArray(wake.contract.inputs).filter(input => !changed.some(key => key === asObject(input).name)), ...changed.filter(key => links[key]).map(key => ({ name: key, ref: links[key] }))];
    review({ base, config: patchObject(base, 'contracts', 'contract_id', wake.id, { inputs }), message: t('ux.wake.signals.later'),
      title: t('ux.save.title'), lines: changed.map(key => ({ label: t('ux.diff.fromTo', { before: t(`ux.wake.signal.${key}`), after: links[key] ? nameOf(links[key]) : t('ux.wake.signal.none') }), text: t(!links[key] ? 'ux.diff.unlinked' : saved[key] ? 'ux.wake.signals.changed' : 'ux.diff.linked') })) });
  };
  const flags = KEYS.map(key => wake.settings[`${key}_enabled`] === true);
  return <>
    <PageHead title={t('ux.wake.signals')} sub={t(file.hot_water ? 'ux.wake.signals.sub' : 'ux.wake.signals.choose')} />
    <Card>
      {KEYS.map(key => { const options = contracts.filter(row => fits(key, row)); return <Field key={key} label={t(`ux.wake.signal.${key}`)} hint={options.length ? undefined : t(`ux.wake.signals.no.${key}`)}>{props => <Select {...props} value={links[key]} onChange={event => setLinks({ ...links, [key]: event.target.value })}>
        <option value="">{t('ux.wake.signal.none')}</option>{links[key] && !options.some(row => row.contract_id === links[key]) && <option value={links[key]}>{nameOf(links[key])}</option>}{options.map(row => <option key={str(row.contract_id)} value={str(row.contract_id)}>{nameOf(str(row.contract_id))}</option>)}</Select>}</Field>; })}
      <p className="ux-small">{t(flags.some(Boolean) ? 'ux.wake.signals.keep' : 'ux.wake.signals.off')}</p>
      <Actions><Button onClick={() => guard.requestClose()}>{t('ux.set.cancel')}</Button><Button variant="primary" onClick={check}>{t('ux.set.check')}</Button></Actions>
    </Card>
    {dialog}{guard.confirmation}
  </>;
}
