import { useState } from 'react';
import { Navigate, useParams } from 'react-router';
import { ButtonLink, Card, Grid, PageHead, Row, Rows } from '@/components/ui/blocks';
import { Field, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { asArray, asObject, str } from '@/features/authoring/model';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { hasTranslation, t } from '@/i18n';
import { fieldLabel } from '@/i18n/codes';
import { isObject } from '@/lib/json';
import { spanOf } from '@/lib/when';
import { joinWords, templatePath, valueWord } from './templates';

interface Step { source: string; target: string; event: string; reason: string }

/** How a state changes, read from the rules of the template. Nothing here is made up. */
export default function FlowPage() {
  const { typeId = '', version = '' } = useParams();
  const src = useAuthoringSource(true);
  const [chosen, setChosen] = useState('');
  const base = templatePath(typeId, version);
  if (src.loading) return <Spinner />;
  const definition = asArray(src.config?.definitions).filter(isObject).find(item => str(item.type_id) === typeId && String(item.type_version) === version);
  const machine = isObject(definition?.machine) ? definition.machine : null;
  if (!machine) return <Navigate to={base} replace />;

  const word = (state: string) => valueWord(typeId, state) ?? fieldLabel(state);
  const states = asArray(machine.states).map(String);
  const deadlines = asObject(machine.deadline_by_state);
  const steps: Step[] = asArray(machine.transitions).filter(isObject).map(row => ({ source: str(row.source), target: str(row.target), event: str(row.event), reason: str(row.reason) }));
  // The planned wake start is its own rule of the template, not one of the listed transitions.
  const planned = asObject(machine.absolute_transition);
  for (const state of asArray(planned.states).map(String)) steps.push({ source: state, target: str(planned.target), event: 'schedule', reason: 'schedule' });
  const moves = steps.filter(step => step.source !== step.target);
  const pairs = [...new Set(moves.map(step => `${step.source}>${step.target}`))];
  const pair = pairs.includes(chosen) ? chosen : pairs[0] ?? '';
  const causes = [...new Set(moves.filter(step => `${step.source}>${step.target}` === pair)
    .map(step => hasTranslation(`ux.flow.cause.${step.reason}`) ? t(`ux.flow.cause.${step.reason}`) : t('ux.flow.cause.other')))];
  const sub = (state: string) => {
    const seconds = Number(asObject(deadlines[state]).duration ?? 0);
    const timeout = moves.find(step => step.source === state && step.event === 'deadline');
    if (seconds && timeout) return t('ux.flow.after', { time: spanOf(seconds * 1000), state: word(timeout.target) });
    const next = [...new Set(moves.filter(step => step.source === state).map(step => word(step.target)))];
    return next.length ? t('ux.flow.next', { states: joinWords(next) }) : t('ux.flow.stays');
  };

  return <>
    <PageHead title={t(typeId === 'sleep.flow' ? 'ux.flow.sleepTitle' : 'ux.flow.title')} sub={t(machine.transition_selection === 'ordered' ? 'ux.flow.ordered' : 'ux.flow.sub')} />
    <Grid>
      <Rows>{states.map((state, index) => <Row key={state} title={t('ux.flow.step', { n: index + 1, state: word(state) })} sub={sub(state)} />)}</Rows>
      <Card>
        {pair && <Field label={t('ux.flow.change')}>{props => <Select {...props} value={pair} onChange={event => setChosen(event.target.value)}>
          {pairs.map(entry => { const [from, to] = entry.split('>') as [string, string]; return <option key={entry} value={entry}>{t('ux.flow.pair', { from: word(from), to: word(to) })}</option>; })}
        </Select>}</Field>}
        {pair && <p className="mt-3">{t('ux.flow.when', { causes: joinWords(causes) })}</p>}
        {Object.keys(deadlines).length > 0 && <p className="ux-small mt-2">{t('ux.flow.restart')}</p>}
        <div className="ux-actions mt-4"><ButtonLink to={`${base}/all?tab=machine`}>{t('ux.tpl.viewRule')}</ButtonLink></div>
      </Card>
    </Grid>
  </>;
}
