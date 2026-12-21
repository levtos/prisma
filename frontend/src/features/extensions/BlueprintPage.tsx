import { useEffect, useMemo, useRef, useState } from 'react';
import { uuid } from '@/lib/uuid';
import { api } from '@/lib/api';
import { t } from '@/i18n';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { FileInput } from '@/components/ui/form';
import { Notice, PageHeader, Panel, PanelHeader } from '@/components/ui/layout';
import { Mask } from '@/components/field/mask';
import { fieldFromSpec, initialValues, typedValue, validateAll, type FieldErrors, type FieldModel, type FieldValue, type FieldValues } from '@/components/field/model';

type Spec = { label: string; help: string; minimum?: number; maximum?: number; default?: number; unit?: string; type?: string; required?: boolean };
type Form = { text: { name: string; help: string; diagnosis: string; unavailable: string }; inputs: Record<string, Spec>; outputs: Record<string, Spec>; settings: Record<string, Spec> };
type Binding = { contract_id: string; settings: Record<string, number>; inputs: Record<string, string> };
type Result = Record<string, unknown>;
type Plan = { plan_id: string; plan_digest: string; target: string; form: Form; users: Binding[]; verdict: string; effects: { affected: string[]; protected_change: boolean }; cases: string[]; comparison: Record<string, { before: Result | null; after: Result; history?: { compared: number; changed: number } | null }> };
type Library = { sources: { ref: string; name: string }[]; versions: { id: string; version: number; name: string }[]; contracts: { id: string; name: string; version: number }[]; pending: (Plan & { pending_id: string; display_revision: number })[]; drafts: { draft_id: string; edit_no: number }[] };
type Draft = { draft_id: string; edit_no: number };

const call = <T,>(action: string, body: unknown = {}) => api<T>('management/extensions/v1/' + action, { method: 'POST', body });
const NAME = 'new_contract_name';

function summary(form: Form, result: Result | null) {
  if (!result) return t('extensions.none');
  if (result.status !== 'valid') return form.text.unavailable;
  return form.text.diagnosis.replace(/\{([a-z0-9_]+)\}/g, (_, key: string) => String(result[key] ?? '–'));
}

/**
 * Transitional extension page, now built on the shared field model. The mask is
 * the replaceable `Mask`; this page only supplies field models and values.
 */
export default function BlueprintPage() {
  const [library, setLibrary] = useState<Library>();
  const [source, setSource] = useState('');
  const [form, setForm] = useState<Form>();
  const [draft, setDraft] = useState<Draft>();
  const [bindings, setBindings] = useState<Binding[]>([]);
  const [users, setUsers] = useState<Binding[]>([]);
  const [values, setValues] = useState<FieldValues>({});
  const [errors, setErrors] = useState<FieldErrors>({});
  const [focusToken, setFocusToken] = useState(0);
  const [plan, setPlan] = useState<Plan>();
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [why, setWhy] = useState('');
  const [discard, setDiscard] = useState(false);
  const opener = useRef<HTMLElement | null>(null);

  const refresh = async () => setLibrary(await call<Library>('list'));
  useEffect(() => { void refresh().catch(() => setError(true)); }, []);

  const named = String(values[NAME] ?? '').trim() !== '';
  const fields = useMemo<FieldModel[]>(() => {
    if (!form) return [];
    const sources = library?.sources.map((entry, index) => ({ value: entry.ref, label: entry.name || t('extensions.sourceNumbered', { label: t('extensions.source'), number: index + 1 }) })) ?? [];
    const own: FieldModel = { name: NAME, kind: 'text', label: t('extensions.name.label'), help: t('extensions.name.help') };
    if (!named) return [own];
    return [
      own,
      ...Object.entries(form.inputs).map(([key, spec]) => fieldFromSpec('input.' + key, spec, { kind: 'choice', choices: sources, required: true })),
      ...Object.entries(form.settings).map(([key, spec]) => fieldFromSpec('setting.' + key, spec)),
    ];
  }, [form, library, named]);
  const baseline = useMemo(() => initialValues(fields), [fields]);
  const dirty = fields.some(field => (values[field.name] ?? baseline[field.name]) !== baseline[field.name]);

  const act = async (fn: () => Promise<void>) => {
    setBusy(true); setError(false); setMessage('');
    try { await fn(); } catch { setError(true); setPlan(undefined); } finally { setBusy(false); }
  };
  const edit = (name: string, value: FieldValue) => {
    setValues(current => ({ ...current, [name]: value }));
    setErrors(current => { const next = { ...current }; delete next[name]; return next; });
    setPlan(undefined);
  };
  const reset = () => { setForm(undefined); setPlan(undefined); setSource(''); setValues({}); setErrors({}); setWhy(''); opener.current?.focus(); };

  async function load(text: string, selected?: Draft) {
    setSource(text); setDraft(selected); setPlan(undefined); setForm(undefined); setValues({}); setErrors({}); setWhy('');
    const checked = await call<Plan>('check', { source: text, bindings: [] });
    setForm(checked.form); setBindings(checked.users); setUsers(checked.users);
    setValues(initialValues(Object.entries(checked.form.settings).map(([key, spec]) => fieldFromSpec('setting.' + key, spec))));
  }
  async function select(target: string) {
    const data = await call<{ source: string }>('show', { target });
    await load(data.source);
  }
  async function openFile(file: File) {
    if (file.size > 2 * 1024 * 1024) throw Error();
    const text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
    if (file.name.endsWith('.json')) {
      const saved = await call<Draft>('import', { bundle: JSON.parse(text) });
      await load((await call<{ source: string }>('show', saved)).source, saved);
    } else await load(text);
  }
  async function save() {
    const next = await call<Draft>(draft ? 'edit' : 'create', { ...draft, source });
    setDraft(next); setMessage(t('extensions.saved')); await refresh();
  }
  /** Checked before the form is locked for a request, so the first problem can take the focus. */
  function check(): boolean {
    const found = validateAll(fields, values);
    setErrors(found);
    if (Object.keys(found).length) { setFocusToken(token => token + 1); return false; }
    return true;
  }
  async function preview() {
    const selected = [...bindings];
    if (named) {
      const inputs = Object.fromEntries(fields.filter(field => field.name.startsWith('input.')).map(field => [field.name.slice(6), String(values[field.name])]));
      const settings = Object.fromEntries(fields.filter(field => field.name.startsWith('setting.')).flatMap(field => { const value = typedValue(field, values[field.name]); return typeof value === 'number' ? [[field.name.slice(8), value]] : []; }));
      selected.push({ contract_id: 'user.' + uuid(), inputs, settings, name: String(values[NAME]).trim() } as Binding);
    }
    setPlan(await call<Plan>('preview', { source, bindings: selected }));
  }
  async function activate() {
    if (!plan) return;
    await call('activate', { plan_id: plan.plan_id, plan_digest: plan.plan_digest, request_id: uuid() });
    reset(); setMessage(t('extensions.active')); await refresh();
  }
  async function download(target: string) {
    const bundle = await call('export', { target });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([JSON.stringify(bundle)], { type: 'application/json' }));
    link.download = target + '.json'; link.click(); URL.revokeObjectURL(link.href);
  }
  const names = (id: string) => library?.contracts.find(contract => contract.id === id)?.name || String(values[NAME] ?? '') || t('extensions.other');

  return <div className="space-y-4">
    <PageHeader title={t('extensions.title')} description={t('extensions.intro')} />
    {error && <Notice tone="bad">{t('extensions.failed')}</Notice>}
    {message && <Notice tone="ok">{message}</Notice>}
    <fieldset disabled={busy} className="min-w-0 space-y-4">
      <Panel><PanelHeader title={t('extensions.library')} /><div className="space-y-3 p-4">
        <FileInput accept=".yaml,.yml,.json" aria-label={t('extensions.file')} onChange={event => { const file = event.target.files?.[0]; if (file) void act(() => openFile(file)); event.target.value = ''; }} />
        {library?.versions.map(version => {
          const key = version.id + '@' + version.version;
          return <div key={key} className="flex flex-wrap gap-2">
            <Button onClick={event => { opener.current = event.currentTarget; void act(() => select(key)); }}>{version.name} · {version.version}</Button>
            <Button onClick={() => void act(() => download(key))}>{t('extensions.export')}</Button>
          </div>;
        })}
        {library?.drafts.map((entry, index) => <Button key={entry.draft_id} onClick={event => { opener.current = event.currentTarget; void act(async () => load((await call<{ source: string }>('show', entry)).source, entry)); }}>{t('extensions.draft')} {index + 1}</Button>)}
      </div></Panel>

      {form && <Panel><PanelHeader title={form.text.name} /><div className="space-y-4 p-4">
        <p className="text-sm text-muted">{form.text.help}</p>
        {users.length > 0 && <fieldset className="space-y-1"><legend className="text-sm font-medium">{t('extensions.users')}</legend>
          {users.map(user => <label key={user.contract_id} className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" className="size-5" checked={bindings.includes(user)} onChange={event => { setPlan(undefined); setBindings(event.target.checked ? [...bindings, user] : bindings.filter(entry => entry !== user)); }} />
            {names(user.contract_id)}
          </label>)}
        </fieldset>}
        <Mask fields={fields} values={{ ...baseline, ...values }} errors={errors} onChange={edit} focusErrorToken={focusToken} />
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => void act(save)}>{t('extensions.save')}</Button>
          <Button onClick={() => { if (check()) void act(preview); }}>{t('extensions.preview')}</Button>
          <Button onClick={() => dirty ? setDiscard(true) : reset()}>{t('extensions.cancel')}</Button>
        </div>
      </div></Panel>}

      {plan && <Panel><PanelHeader title={t('extensions.preview')} /><div className="space-y-3 p-4">
        <p>{t('extensions.affected', { count: plan.effects.affected.length })}</p>
        <p>{t('extensions.cases', { count: plan.cases.length })}</p>
        {plan.verdict === 'incomplete' && <Notice tone="warn">{t('extensions.gaps')}</Notice>}
        {plan.effects.protected_change && <Notice tone="warn">{t('extensions.protected')}</Notice>}
        {Object.entries(plan.comparison).map(([id, change]) => <div key={id}><strong>{names(id)}</strong>
          <p>{t('extensions.before')} {summary(plan.form, change.before)}</p>
          <p>{t('extensions.after')} {summary(plan.form, change.after)}</p>
          {change.history && <p>{t('extensions.history', { count: change.history.compared, changed: change.history.changed })}</p>}</div>)}
        <Button variant="primary" onClick={() => void act(activate)}>{t('extensions.activate')}</Button>
      </div></Panel>}

      {library?.pending.map(item => <Panel key={item.pending_id}><PanelHeader title={t('extensions.waiting')} /><div className="space-y-2 p-4">
        <p>{item.form.text.name} · {t('extensions.affected', { count: item.effects.affected.length })}</p>
        {item.verdict === 'incomplete' && <Notice tone="warn">{t('extensions.gaps')}</Notice>}
        {item.effects.protected_change && <Notice tone="warn">{t('extensions.protected')}</Notice>}
        {Object.entries(item.comparison).map(([id, change]) => <p key={id}>{names(id)} · {summary(item.form, change.before)} → {summary(item.form, change.after)}</p>)}
        {(['accept', 'reject'] as const).map(action => <Button key={action} onClick={() => void act(async () => {
          const result = await call<{ previous_effects?: unknown }>(action, { pending_id: item.pending_id, display_revision: item.display_revision, request_id: uuid() });
          setMessage(result.previous_effects ? t('extensions.changed') : t('extensions.done')); await refresh();
        })}>{t('extensions.' + action)}</Button>)}
      </div></Panel>)}
      {library?.contracts.map(contract => <Button key={contract.id} onClick={() => void act(async () => {
        const explained = await call<{ trace: { result?: Result }; binding: { target: string } }>('explain', { target: contract.id });
        const checked = await call<Plan>('check', { target: explained.binding.target, bindings: [] });
        setWhy(explained.trace.result ? summary(checked.form, explained.trace.result) : checked.form.text.unavailable);
      })}>{contract.name} · {contract.version} · {t('extensions.why')}</Button>)}
      {why && <Notice>{why}</Notice>}
    </fieldset>
    <ConfirmDialog open={discard} onOpenChange={setDiscard} title={t('extensions.discard.title')} description={t('extensions.discard.body')} confirmLabel={t('extensions.discard.confirm')} tone="danger" onConfirm={() => { setDiscard(false); reset(); }} />
  </div>;
}
