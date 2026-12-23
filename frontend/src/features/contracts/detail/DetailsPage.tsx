import { useState } from 'react';
import { LayoutPanel, PanelLayout } from '@/components/PanelLayout';
import { Actions, ButtonLink, Card, PageHead, Stack } from '@/components/ui/blocks';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Panel, PanelHeader } from '@/components/ui/layout';
import { asArray, asObject, str } from '@/features/authoring/model';
import { contractHref, ObjectReadLink } from '@/features/authoring/ObjectReadLinks';
import { consumersOfContract } from '@/features/authoring/usage';
import { EditorialPanel } from '@/features/editorial/Editorial';
import { t } from '@/i18n';
import { fieldLabel } from '@/i18n/codes';
import { isObject } from '@/lib/json';
import { ContractParameters } from '../ContractParameters';
import { ContractTemplateLink, InputReadLinks } from '../ContractReadLinks';
import { ContractSummary } from '../ContractSummary';
import { contractSources, contractTitle } from '../presentation';
import { SleepUpgrade } from '../SleepUpgrade';
import { WakePlanningDialog } from '../WakePlanningDialog';
import type { Detail } from './useDetail';

/** Every value, source, setting and command of a contract, for those who want to look closely. */
export function DetailsPage({ detail, onExact }: { detail: Detail; onExact: () => void }) {
  const { contract, config, entry, envelope } = detail; const [wake, setWake] = useState(false);
  const contracts = asArray(config.contracts).filter(isObject); const pointer = `/contracts/${contracts.findIndex(row => row.contract_id === detail.id)}`;
  const inputs = asArray(contract.inputs).filter(isObject); const bound = contractSources(detail.id, config, []); const consumers = consumersOfContract(config, detail.id);
  const names = [...new Set([...(entry?.inputs.map(input => input.name) ?? []), ...inputs.map(input => str(input.name))])]; const parameters = asObject(entry?.parameterSchema?.properties);
  return <>
    <PageHead title={t('ux.contract.details')} sub={t('ux.contract.named', { name: detail.asked.name })} action={<Button variant="primary" onClick={onExact}>{t('ux.set.exact')}</Button>} />
    {contract.type_id === 'sleep.flow' && <SleepUpgrade />}
    <Stack>
      {envelope ? <ContractSummary envelope={envelope} stale={detail.stale} fields={detail.fields} config={config} machine={entry?.machine ?? false} contracts={detail.live} />
        : <Card><p>{t(detail.draftOnly ? 'ux.contract.draft.text' : !detail.asked.enabled ? 'ux.contract.off.note' : 'ux.contract.waiting')}</p></Card>}
      <Actions>
        <ButtonLink to={`/settings/diagnostics?contract=${encodeURIComponent(detail.id)}`}>{t('ux.detail.diagnose')}</ButtonLink>
        {parameters.wake_settings && <Button onClick={() => setWake(true)}>{t('ux.detail.wakeRules')}</Button>}
      </Actions>
      <EditorialPanel object={{ kind: 'contract', id: detail.id }} />
      <PanelLayout view="contract.dependencies">
        <LayoutPanel id="inputs" title={t('features.contracts.ContractDetailPage.eingange_53fb39')} span={2}><Panel>
          <PanelHeader title={t('features.contracts.ContractDetailPage.eingange_hangt_ab_von_24b089')} />
          <ul className="divide-y divide-line">
            {names.length === 0 && <li className="px-4 py-3 text-sm text-muted">{t('features.contracts.ContractDetailPage.keine_eingange_gebunden_b03857')}</li>}
            {names.map(name => { const declaration = entry?.inputs.find(input => input.name === name); const input = bound.find(item => item.inputName === name); return <li key={name} className="space-y-1 px-4 py-3 text-sm">
              <div className="flex flex-wrap items-center gap-x-2"><span className="font-medium">{fieldLabel(name)}</span>
                {declaration && <Badge tone={declaration.required ? 'accent' : 'neutral'}>{t(declaration.required ? 'editors.RegistryObjects.pflicht_6a047f' : 'editors.RegistryObjects.optional_ec91fd')}</Badge>}</div>
              {input ? <><p className="text-muted">{input.name}</p><InputReadLinks input={input} config={config} /></> : <p className="text-muted">{t('editors.RegistryObjects.nicht_gebunden_4105e9')}</p>}
            </li>; })}
          </ul>
        </Panel></LayoutPanel>
        <LayoutPanel id="consumers" title={t('features.contracts.ContractDetailPage.verwendet_von_656221')} span={1}><Panel>
          <PanelHeader title={t('features.contracts.ContractDetailPage.verwendet_von_656221')} description={t('features.contracts.ContractDetailPage.contracts_die_diesen_contract_als_eingang_nutzen_763bf2')} />
          <ul className="divide-y divide-line">
            {consumers.length === 0 && <li className="px-4 py-3 text-sm text-muted">{t('features.contracts.ContractDetailPage.kein_anderer_contract_nutzt_ihn_4582b8')}</li>}
            {consumers.map(id => <li key={id} className="px-4 py-2.5 text-sm"><ObjectReadLink to={contractHref(id)}>{contractTitle(contracts.find(row => row.contract_id === id), id)}</ObjectReadLink></li>)}
          </ul>
        </Panel></LayoutPanel>
        <LayoutPanel id="type" title={t('features.contracts.ContractDetailPage.typ_1b0241')}><Panel>
          <PanelHeader title={t('a2.read.template')} />
          <div className="p-4 text-sm"><ContractTemplateLink contract={contract} config={config} showVersion /></div>
        </Panel></LayoutPanel>
      </PanelLayout>
      <Panel className="p-4"><h2 className="ux-h2 mb-3">{t('a2.parameters.contractTitle')}</h2><ContractParameters entry={entry} value={asObject(contract.parameters)} pointer={`${pointer}/parameters`} /></Panel>
    </Stack>
    {wake && entry?.parameterSchema && <WakePlanningDialog envelope={envelope} base={config} contractId={detail.id} parameterSchema={entry.parameterSchema} onClose={() => setWake(false)} />}
  </>;
}
