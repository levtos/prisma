import { render, screen, within } from '@testing-library/react';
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

const withSetting = (calls: string[]) => vi.mocked(api).mockImplementation(async (path: string) => {
  const action = path.split('/').pop()!;
  calls.push(action);
  if (action === 'list') return { versions: [{ id: 'sample', name: 'Beispiel', version: 2 }], sources: [{ ref: 'source-a', name: 'Quelle A' }], contracts: [], drafts: [], pending: [] };
  if (action === 'show') return { source: 'example' };
  return { users: [], form: { text: { name: 'Beispiel', help: 'Wähle die Quellen.', diagnosis: '', unavailable: '' }, inputs: { start: { label: 'Beginn', help: 'Wähle den Anfang.' } }, settings: { digits: { type: 'integer', label: 'Nachkommastellen', help: 'Wähle die Genauigkeit.', minimum: 0, maximum: 2, default: 0, unit: 'Stellen' } }, outputs: {} }, cases: [], effects: { affected: [] }, comparison: {}, verdict: 'green', plan_id: 'plan', plan_digest: 'digest' };
});

it('marks a wrong value at its field, sends nothing and focuses it', async () => {
  const user = userEvent.setup();
  const calls: string[] = [];
  withSetting(calls);
  render(<BlueprintPage />);
  await user.click(await screen.findByText('Beispiel · 2'));
  await user.type(await screen.findByRole('textbox', { name: /Name des neuen Vertrags/ }), 'Mein Vertrag');
  const digits = await screen.findByRole('textbox', { name: /Nachkommastellen/ });
  expect(digits).toHaveValue('0');
  await user.clear(digits);
  await user.type(digits, '5');
  await user.click(screen.getByRole('button', { name: 'Auswirkungen zeigen' }));
  expect(calls).not.toContain('preview');
  expect(screen.getAllByText(/„Nachkommastellen“ ist zu groß – wähle höchstens 2 Stellen\./).length).toBeGreaterThan(0);
  expect(screen.getByText(/„Beginn“|Bitte gib „Beginn“ an\./, { selector: 'p' })).toBeInTheDocument();
  expect(screen.getByRole('combobox', { name: /Beginn/ })).toHaveFocus();
  expect(screen.getByText('2 Angaben brauchen deine Aufmerksamkeit.')).toBeVisible();
});

it('asks before discarding entered values but not for an untouched mask', async () => {
  const user = userEvent.setup();
  const calls: string[] = [];
  withSetting(calls);
  render(<BlueprintPage />);
  await user.click(await screen.findByText('Beispiel · 2'));
  await user.click(await screen.findByRole('button', { name: 'Abbrechen' }));
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(screen.queryByRole('textbox', { name: /Name des neuen Vertrags/ })).not.toBeInTheDocument();
  const opener = screen.getByText('Beispiel · 2');
  await user.click(opener);
  await user.type(await screen.findByRole('textbox', { name: /Name des neuen Vertrags/ }), 'Entwurf');
  await user.click(screen.getByRole('button', { name: 'Abbrechen' }));
  const dialog = await screen.findByRole('alertdialog');
  expect(within(dialog).getByText('Bearbeitung abbrechen?')).toBeVisible();
  expect(calls).not.toContain('activate');
  await user.click(within(dialog).getByRole('button', { name: 'Eingaben verwerfen' }));
  expect(screen.queryByRole('textbox', { name: /Name des neuen Vertrags/ })).not.toBeInTheDocument();
  expect(opener).toHaveFocus();
});
