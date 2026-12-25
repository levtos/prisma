import { useQueryClient } from '@tanstack/react-query';
import { Calculator, Copy, FileCode, Workflow } from 'lucide-react';
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { Actions, BackLink, Card, Grid, PageHead, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Field, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { refusalText, useOverview } from './server';
import { catalog, draftPath } from './tools';

const KINDS = [['blueprint', Workflow], ['tool', Calculator], ['python', FileCode], ['copy', Copy]] as const;
type Kind = typeof KINDS[number][0];

/** A new rule or tool of your own: a small working beginning, or a copy of anything that exists. */
export default function ToolNewPage() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const overview = useOverview();
  const [kind, setKind] = useState<Kind>(params.has('from') ? 'copy' : 'blueprint');
  const [from, setFrom] = useState(params.get('from') ?? '');
  const [name, setName] = useState('');
  const [wrong, setWrong] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  if (overview.isError) return <Notice tone="bad">{refusalText(overview.error)}</Notice>;
  if (!overview.data) return <Spinner />;
  const all = catalog(overview.data);
  const groups = [[t('ux.tools.blueprints'), all.blueprints], [t('ux.tools.examples'), all.examples], [t('ux.tools.helpers'), all.tools]] as const;
  const missing = { name: !name.trim(), from: kind === 'copy' && !from };

  const create = async () => {
    setWrong(true); setError('');
    if (missing.name || missing.from) return;
    setBusy(true);
    try {
      const draft = await extensions<{ draft_id: string }>('create', { copy: name.trim(), ...(kind === 'copy' ? { target: from } : { start: kind }) });
      await client.invalidateQueries({ queryKey: ['extensions'] });
      // A beginning explains itself in its text; a copy opens where its values are changed.
      void navigate(draftPath(draft.draft_id, kind === 'copy' ? '' : 'text'));
    } catch (failure) { setError(refusalText(failure)); setBusy(false); }
  };

  return <>
    <BackLink to="/tools">{t('ux.tools.title')}</BackLink>
    <PageHead title={t('ux.tools.new.title')} sub={t('ux.tools.new.sub')} />
    <Grid>
      <Stack>
        <Section title={t('ux.tools.new.kind')}>
          <Card role="radiogroup" aria-label={t('ux.tools.new.kind')}>{KINDS.map(([id, Icon]) => <label key={id} className="flex min-h-11 cursor-pointer items-center gap-3 py-2">
            <input type="radio" name="kind" className="size-5 shrink-0 accent-[var(--primary)]" checked={kind === id} onChange={() => setKind(id)} />
            <span className="min-w-0 flex-1">{t(`ux.tools.new.${id}`)}<span className="ux-small block">{t(`ux.tools.new.${id}.sub`)}</span></span>
            <Icon size={18} strokeWidth={1.75} aria-hidden="true" />
          </label>)}</Card>
        </Section>
      </Stack>
      <Stack>
        <Card>
          {kind === 'copy' && <Field label={t('ux.tools.new.from')} errors={wrong && missing.from ? [{ code: 'required', message: t('ux.tools.new.fromMissing') }] : []}>{props => <Select {...props} className="min-h-11" value={from} onChange={event => setFrom(event.target.value)}>
            <option value="">{t('field.choice.empty')}</option>
            {groups.map(([label, entries]) => entries.length > 0 && <optgroup key={label} label={label}>{entries.map(entry => <option key={entry.target} value={entry.target}>{entry.name}</option>)}</optgroup>)}
            {from && !groups.some(([, entries]) => entries.some(entry => entry.target === from)) && <option value={from}>{t('ux.tools.new.thisVersion')}</option>}
          </Select>}</Field>}
          <Field label={t('ux.tools.new.name')} errors={wrong && missing.name ? [{ code: 'required', message: t('ux.tools.new.nameMissing') }] : []}>{props => <Input {...props} maxLength={80} value={name} onChange={event => setName(event.target.value)} />}</Field>
          <p className="ux-small">{t('ux.tools.new.inactive')}</p>
          {error && <Notice tone="bad">{error}</Notice>}
          <Actions><Button variant="primary" disabled={busy} onClick={() => void create()}>{t('ux.tools.new.create')}</Button></Actions>
        </Card>
      </Stack>
    </Grid>
  </>;
}
