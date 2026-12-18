import { useState } from 'react';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import { patchObject } from '@/features/authoring/ObjectActions';
import { asArray, asObject } from '@/features/authoring/model';
import { isObject } from '@/lib/json';
import { t } from '@/i18n';

export function SleepSources({ contractId }: { contractId: string }) {
  const [file,setFile] = useState<string>();
  const [invalid,setInvalid] = useState(false);
  return <div className="my-3 text-sm">
    <label>{t('somnus.load')} <input type="file" accept=".json" onChange={async event => {
      const selected = event.target.files?.[0];
      event.target.value = '';
      if (!selected) return;
      setInvalid(false);
      if (selected.size > 4096) { setInvalid(true); return; }
      setFile(await selected.text());
    }} /></label>
    {invalid && <p role="alert">{t('somnus.invalid')}</p>}
    {file !== undefined && <SourceLinks file={file} id={contractId} close={() => setFile(undefined)} />}
  </div>;
}

function SourceLinks({ file, id, close }: { file: string; id: string; close: () => void }) {
  const base = useEditorBase();
  const contracts = asArray(base.contracts).filter(isObject);
  const flow = contracts.find(c => c.contract_id === id);
  const links: {name:string;ref:string}[] = [];
  try {
    const data = asObject(JSON.parse(file));
    if (!flow || data.format !== 'prisma.sleep.sources.v1') throw Error();
    for (const name of ['floor_door','hot_water']) {
      const ref = data[name];
      if (typeof ref !== 'string' || !contracts.some(c => c.contract_id === ref && c.enabled !== false &&
        (name === 'hot_water' ? c.type_id === 'climate.shower_active' : String(c.type_id).startsWith('opening.')))) throw Error();
      links.push({name,ref});
    }
  } catch { return <p role="alert">{t('somnus.invalid')}</p>; }
  const inputs = [...asArray(flow.inputs).filter(i => !links.some(l => l.name === asObject(i).name)),...links];
  return <DraftEditor title={t('somnus.load')} description={t('somnus.links')} base={base} dirty input={links}
    plan={() => ({config:patchObject(base,'contracts','contract_id',id,{inputs})})} onClose={close}>
    {links.map(link => <p key={link.name}>{link.ref}</p>)}
  </DraftEditor>;
}
