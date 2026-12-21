import { useEffect, useState } from 'react';
import { uuid } from '@/lib/uuid';
import { api } from '@/lib/api';
import { t } from '@/i18n';
import { Button } from '@/components/ui/button';
import { Notice, PageHeader, Panel, PanelHeader } from '@/components/ui/layout';

type Field = { label: string; help: string; minimum?: number; maximum?: number; default?: number; unit?: string };
type Form = { text: { name: string; help: string; diagnosis: string; unavailable: string }; inputs: Record<string, Field>; outputs: Record<string, Field>; settings: Record<string,Field> };
type Binding = {contract_id: string; settings: Record<string,number>; inputs: Record<string,string>};
type Result = Record<string,unknown>;
type Plan = { plan_id:string; plan_digest:string; target:string; form:Form; users:Binding[]; verdict:string; effects:{ affected:string[];protected_change:boolean }; cases:string[]; comparison:Record<string,{before:Result|null;after:Result;history?:{compared:number;changed:number}|null}>};
type Library = {sources:{ref:string;name:string}[]; versions:{id:string;version:number;name:string}[]; contracts:{id:string;name:string;version:number}[]; pending:(Plan & {pending_id:string; display_revision:number})[];drafts:{draft_id:string;edit_no:number}[]};
type Draft={draft_id:string;edit_no:number};
const call = <T,>(action:string, body:unknown = {}) => api<T>('management/extensions/v1/'+action,{method:'POST',body});
const fieldStyle='block w-full rounded-md border bg-background p-2';
function summary(form:Form,r:Result|null) {
  if (!r) return t('extensions.none');
  if (r.status!=='valid') return form.text.unavailable;
  return form.text.diagnosis.replace(/\{([a-z0-9_]+)\}/g,(_,key:string)=>String(r[key]??'–'));
}

export default function BlueprintPage(){
  const [library,setLibrary]=useState<Library>();
  const [source,setSource]=useState('');
  const [form,setForm]=useState<Form>();
  const [draft,setDraft]=useState<Draft>();
  const [bindings,setBindings]=useState<Binding[]>([]);
  const [users,setUsers]=useState<Binding[]>([]);
  const [name,setName]=useState('');
  const [inputs,setInputs]=useState<Record<string,string>>({});
  const [settings,setSettings]=useState<Record<string,number>>({});
  const [plan,setPlan]=useState<Plan>();
  const [message,setMessage]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState(false);
  const [why,setWhy]=useState('');
  const refresh=async()=>setLibrary(await call<Library>('list'));
  useEffect(()=>{void refresh().catch(()=>setError(true));},[]);
  const act=async(fn:()=>Promise<void>)=>{
    setBusy(true);setError(false);setMessage('');
    try{await fn();}catch{setError(true);setPlan(undefined);}finally{setBusy(false);}
  };
  async function load(text:string,d?:Draft){
    setSource(text);setDraft(d);setPlan(undefined);setForm(undefined);setInputs({});setSettings({});setName('');setWhy('');
    const p=await call<Plan>('check',{source:text,bindings:[]});
    setForm(p.form);setBindings(p.users);setUsers(p.users);
  }
  async function select(target:string){
    const data=await call<{source:string}>('show',{target});
    await load(data.source);
  }
  async function openFile(file:File){
    if(file.size>2*1024*1024)throw Error();
    const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    if(file.name.endsWith('.json')){
      const saved=await call<Draft>('import',{bundle:JSON.parse(text)});
      await load((await call<{source:string}>('show',saved)).source,saved);
    }else await load(text);
  }
  async function save(){
    const next=await call<Draft>(draft?'edit':'create',{...draft,source});
    setDraft(next);setMessage(t('extensions.saved'));await refresh();
  }
  async function preview(){
    const selected=[...bindings];
    if(name.trim())selected.push({contract_id:'user.'+uuid(),inputs,settings,name:name.trim()} as Binding);
    setPlan(await call<Plan>('preview',{source,bindings:selected}));
  }
  async function activate(){
    if(!plan)return;
    await call('activate',{plan_id:plan.plan_id,plan_digest:plan.plan_digest,request_id:uuid()});
    setPlan(undefined);setSource('');setForm(undefined);setMessage(t('extensions.active'));await refresh();
  }
  async function download(target:string){
    const bundle=await call('export',{target});
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([JSON.stringify(bundle)],{type:'application/json'}));
    link.download=target+'.json';link.click();URL.revokeObjectURL(link.href);
  }
  const names=(id:string)=>library?.contracts.find(c=>c.id===id)?.name||name||t('extensions.other');
  return <div className="space-y-4">
    <PageHeader title={t('extensions.title')} description={t('extensions.intro')} />
    {error&&<Notice tone="bad">{t('extensions.failed')}</Notice>}
    {message&&<Notice tone="ok">{message}</Notice>}
    <fieldset disabled={busy} className="min-w-0 space-y-4">
      <Panel><PanelHeader title={t('extensions.library')}/><div className="space-y-3 p-4">
        <label>{t('extensions.file')}<input className={fieldStyle} type="file" accept=".yaml,.yml,.json" onChange={e=>{const f=e.target.files?.[0];if(f)void act(()=>openFile(f));e.target.value='';}}/></label>
        {library?.versions.map(v=>{const key=v.id+'@'+v.version;return <div key={key} className="flex flex-wrap gap-2">
          <Button onClick={()=>void act(()=>select(key))}>{v.name} · {v.version}</Button>
          <Button onClick={()=>void act(()=>download(key))}>{t('extensions.export')}</Button></div>})}
        {library?.drafts.map((d,i)=><Button key={d.draft_id} onClick={()=>void act(async()=>load((await call<{source:string}>('show',d)).source,d))}>{t('extensions.draft')} {i+1}</Button>)}
      </div></Panel>

      {form&&<Panel><PanelHeader title={form.text.name}/><div className="space-y-3 p-4">
        <p>{form.text.help}</p>
        {users.map(user=><label key={user.contract_id} className="block"><input type="checkbox" checked={bindings.includes(user)} onChange={e=>{setPlan(undefined);setBindings(e.target.checked?[...bindings,user]:bindings.filter(b=>b!==user));}}/> {names(user.contract_id)}</label>)}
        <label className="block">{t('extensions.new')}<input className={fieldStyle} value={name} onChange={e=>{setName(e.target.value);setPlan(undefined);}}/></label>
        {name.trim()&&<div className="grid gap-3 md:grid-cols-2">
          {Object.entries(form.inputs).map(([k,p])=><label key={k}>{p.label}
            <select className={fieldStyle} value={inputs[k]??''} onChange={e=>{setInputs({...inputs,[k]:e.target.value});setPlan(undefined);}}>
              <option value="">{t('extensions.pick')}</option>
              {library?.sources.map((s,i)=><option key={s.ref} value={s.ref}>{s.name||t('extensions.source')+' '+(i+1)}</option>)}
            </select><small>{p.help}</small></label>)}
          {Object.entries(form.settings).map(([k,p])=><label key={k}>{p.label} {p.unit}
            <input type="number" className={fieldStyle} min={p.minimum} max={p.maximum} value={settings[k]??p.default??''} onChange={e=>{setSettings({...settings,[k]:e.target.valueAsNumber});setPlan(undefined);}}/>
            <small>{p.help}</small></label>)}
        </div>}
        <div className="flex flex-wrap gap-2">
          <Button onClick={()=>void act(save)}>{t('extensions.save')}</Button>
          <Button onClick={()=>void act(preview)}>{t('extensions.preview')}</Button>
          <Button onClick={()=>{setForm(undefined);setPlan(undefined);setSource('');}}>{t('extensions.cancel')}</Button>
        </div>
      </div></Panel>}
      {plan&&<Panel><PanelHeader title={t('extensions.preview')}/><div className="space-y-3 p-4">
        <p>{t('extensions.affected',{count:plan.effects.affected.length})}</p>
        <p>{t('extensions.cases',{count:plan.cases.length})}</p>
        {plan.verdict==='incomplete'&&<Notice tone="warn">{t('extensions.gaps')}</Notice>}
        {plan.effects.protected_change&&<Notice tone="warn">{t('extensions.protected')}</Notice>}
        {Object.entries(plan.comparison).map(([id,c])=><div key={id}><strong>{names(id)}</strong>
          <p>{t('extensions.before')} {summary(plan.form,c.before)}</p>
          <p>{t('extensions.after')} {summary(plan.form,c.after)}</p>
          {c.history&&<p>{t('extensions.history',{count:c.history.compared,changed:c.history.changed})}</p>}</div>)}
        <Button variant="primary" onClick={()=>void act(activate)}>{t('extensions.activate')}</Button>
      </div></Panel>}
      {library?.pending.map(item=><Panel key={item.pending_id}><PanelHeader title={t('extensions.waiting')}/><div className="space-y-2 p-4">
        <p>{item.form.text.name} · {t('extensions.affected',{count:item.effects.affected.length})}</p>
        {item.verdict==='incomplete'&&<Notice tone="warn">{t('extensions.gaps')}</Notice>}
        {item.effects.protected_change&&<Notice tone="warn">{t('extensions.protected')}</Notice>}
        {Object.entries(item.comparison).map(([id,c])=><p key={id}>{names(id)} · {summary(item.form,c.before)} → {summary(item.form,c.after)}</p>)}
        {(['accept','reject'] as const).map(action=><Button key={action} onClick={()=>void act(async()=>{
          const result=await call<{previous_effects?:unknown}>(action,{pending_id:item.pending_id,display_revision:item.display_revision,request_id:uuid()});
          setMessage(result.previous_effects?t('extensions.changed'):t('extensions.done'));await refresh();
        })}>{t('extensions.'+action)}</Button>)}
      </div></Panel>)}
      {library?.contracts.map(c=><Button key={c.id} onClick={()=>void act(async()=>{
        const x=await call<{trace:{result?:Result};binding:{target:string}}>('explain',{target:c.id});
        const p=await call<Plan>('check',{target:x.binding.target,bindings:[]});
        setWhy(x.trace.result?summary(p.form,x.trace.result):p.form.text.unavailable);
      })}>{c.name} · {c.version} · {t('extensions.why')}</Button>)}
      {why&&<Notice>{why}</Notice>}
    </fieldset>
  </div>;
}
