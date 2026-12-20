import { patternsFor } from '@/features/sources/MailboxCalendar';
import { useState } from 'react';
import { t } from '@/i18n';
import { SchemaForm } from '@/editors/SchemaForm';
import { asArray, asObject } from '@/features/authoring/model';
import { patchObject } from '@/features/authoring/ObjectActions';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import type { JsonSchema } from '@/lib/capabilities';
import { clone, deepEqual, isObject } from '@/lib/json';
import { formatTime } from '@/lib/format';
import type { Envelope, Registry } from '@/lib/types';

export function WakePlanningDialog({ base: openedConfig, contractId, parameterSchema, onClose, envelope }: { envelope?: Envelope | null; base?: Registry; contractId: string; parameterSchema: JsonSchema; onClose: () => void }) {
  const base = useEditorBase(openedConfig);
  const index = asArray(base.contracts).findIndex(row => isObject(row) && row.contract_id === contractId);
  const parameters = asObject(asObject(asArray(base.contracts)[index]).parameters);
  const initial = asObject(parameters.wake_settings);
  const [planning, setPlanning] = useState(() => clone(initial.vacation_pattern === undefined ? initial : { ...initial, vacation_pattern: patternsFor(initial.vacation_pattern) }));
  const schema = { ...parameterSchema, properties: { wake_settings: asObject(parameterSchema.properties).wake_settings! }, required: ['wake_settings'] };
  const fields = envelope?.fields;
  const floor = fields?.wake_floor_at;
  const source = fields?.wake_floor_source;
  const decision = fields?.wake_decision;
  return <DraftEditor base={base} dirty={!deepEqual(initial, planning)} input={planning} plan={() => ({ config: patchObject(base, 'contracts', 'contract_id', contractId, { parameters: { ...parameters, wake_settings: planning } }) })} size="xl" onClose={onClose} title={t('b22.wake.edit')} description={t('b22.wake.help')}>
    {decision?.status === 'valid' && decision.value === 'absent' && <p>{t('wake.absent')}</p>}
    {decision?.status === 'valid' && decision.value === 'manual_time' && <p>{t('wake.manual')}</p>}
    {floor?.status === 'valid' && source?.status === 'valid' && <p>{t('wake.floor.current', { time: formatTime(String(floor.value)) })} {t('wake.floor.' + String(source.value))}</p>}
    {decision && ['unknown','unresolved'].includes(decision.status) && <p>{t('wake.checkCalendar')}</p>}
    <SchemaForm root={schema} node={schema} pointer={`/contracts/${index}/parameters`} value={{ wake_settings: planning }} onChange={next => setPlanning(asObject(asObject(next).wake_settings))} />
  </DraftEditor>;
}
