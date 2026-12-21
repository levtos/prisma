import { useId, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { DraftEditor, useEditorBase } from '@/features/authoring/DraftEditor';
import { patchObject } from '@/features/authoring/ObjectActions';
import { asArray, asObject, str } from '@/features/authoring/model';
import { fieldLabel } from '@/i18n/codes';
import { isObject } from '@/lib/json';
import { t } from '@/i18n';

/** "Wecksignale aus Datei zuordnen" as a Prisma button next to the wake planning (#294 U1). */
export function SleepSources({ contractId }: { contractId: string }) {
  const [file, setFile] = useState<string>();
  const [invalid, setInvalid] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const help = useId();
  return <>
    <Button aria-describedby={help} title={t('somnus.load.help')} onClick={() => input.current?.click()}>{t('somnus.load')}</Button>
    <span id={help} className="sr-only">{t('somnus.load.help')}</span>
    <input ref={input} type="file" accept=".json" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={async event => {
      const selected = event.target.files?.[0];
      event.target.value = '';
      if (!selected) return;
      setInvalid(false);
      if (selected.size > 4096) { setInvalid(true); return; }
      setFile(await selected.text());
    }} />
    {invalid && <p role="alert" className="basis-full text-sm">{t('somnus.invalid')}</p>}
    {file !== undefined && <SourceLinks file={file} id={contractId} close={() => setFile(undefined)} />}
  </>;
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
    <ul className="list-disc space-y-1 pl-5 text-sm">{links.map(link => <li key={link.name}>{t('somnus.load.link', { name: fieldLabel(link.name), target: str(contracts.find(c => c.contract_id === link.ref)?.display_name) || link.ref })}</li>)}</ul>
  </DraftEditor>;
}
