import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import BlueprintPage from './BlueprintPage';
import { api } from '@/lib/api';

vi.mock('@/lib/api',()=>({api:vi.fn()}));

it('separates selecting, previewing, aborting and committing a saved version',async()=>{
  const user=userEvent.setup();
  const calls:string[]=[];
  vi.mocked(api).mockImplementation(async(path:string)=>{
    const action=path.split('/').pop()!;
    calls.push(action);
    if(action==='list')return {versions:[{id:'sample',name:'Beispiel',version:2}],sources:[],contracts:[],drafts:[],pending:[]};
    if(action==='show')return {source:'example'};
    return {users:[],form:{text:{name:'Beispiel',help:'Wähle die Quellen.'},inputs:{},settings:{}},cases:['one'],effects:{affected:[]},comparison:{},verdict:'green',plan_id:'plan',plan_digest:'digest'};
  });
  render(<BlueprintPage/>);
  await user.click(await screen.findByText('Beispiel · 2'));
  await user.click(await screen.findByRole('button',{name:'Auswirkungen zeigen'}));
  expect(await screen.findByText('0 Verträge betroffen')).toBeInTheDocument();
  await user.click(screen.getByText('Abbrechen'));
  expect(calls).not.toContain('activate');
  await user.click(screen.getByText('Beispiel · 2'));
  await user.click(await screen.findByRole('button',{name:'Auswirkungen zeigen'}));
  await user.click(await screen.findByRole('button',{name:'Aktivieren'}));
  expect(calls.filter(action=>action==='activate')).toHaveLength(1);
});
