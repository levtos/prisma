import { useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { Plus, X } from 'lucide-react';
import { Actions, BackLink, ButtonLink, Card, PageHead, TextButton } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { Field, Input, Select } from '@/components/ui/form';
import { Notice, Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { DraftEditor } from '@/features/authoring/DraftEditor';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { t } from '@/i18n';
import type { JsonObject } from '@/lib/json';
import { HOME } from './MailboxHome';
import { openTitles, patchWords, shownWord, storedWord, wordLists, wordOwner, type ListKey } from './words';

const SLUGS: Record<string, [ListKey, string]> = { urlaub: ['vacation_pattern', 'vacation'], krank: ['sick_pattern', 'sick'], abwesend: ['absent_pattern', 'absent'] };

function useOwner() {
  const source = useAuthoringSource();
  return { loading: source.loading, config: source.config as JsonObject | undefined, owner: wordOwner(source.config) };
}
const back = () => <BackLink to={HOME}>{t('ux.mailbox.back')}</BackLink>;

/** "Wörter für …": the words of one kind of day. */
export default function WordsPage() {
  const { kind: slug = '' } = useParams();
  const { loading, config, owner } = useOwner();
  const [list, name] = SLUGS[slug] ?? SLUGS.urlaub!;
  const title = <PageHead title={t('ux.mailbox.words.title', { kind: t(`ux.mailbox.kind.${name}`) })} sub={t('ux.mailbox.words.sub')} />;
  if (loading) return <>{back()}{title}<Spinner /></>;
  if (!config || !owner || !wordLists(owner).keys.includes(list)) return <>{back()}{title}<Notice tone="warn">{t(owner ? 'ux.mailbox.words.single' : 'somnus.none')}</Notice></>;
  return <>{back()}{title}<ReadOnlyNotice what={t('ux.mailbox.words')} /><WordsForm key={list} list={list} name={name} config={config} owner={owner} /></>;
}

function WordsForm({ list, name, config, owner }: { list: ListKey; name: string; config: JsonObject; owner: JsonObject }) {
  const stored = wordLists(owner).lists;
  const initial = stored[list].map(pattern => ({ text: shownWord(pattern), original: pattern as string | undefined }));
  const [rows, setRows] = useState(initial.length ? initial : [{ text: '', original: undefined }]);
  const [last, setLast] = useState(false);
  const [checking, setChecking] = useState(false);
  const filled = rows.filter(row => row.text.trim() || row.original !== undefined);
  const patterns = filled.map(row => storedWord(row.text, row.original));
  const empty = patterns.some(pattern => !pattern);
  const twice = new Set(patterns.map(pattern => pattern.toLowerCase())).size !== patterns.length;
  const changed = JSON.stringify(patterns) !== JSON.stringify(stored[list]);
  const problem = empty ? t('ux.mailbox.words.empty') : twice ? t('ux.mailbox.words.twice') : '';
  const remove = (index: number) => setRows(current => current.filter((_, other) => other !== index));
  const title = t('ux.mailbox.words.title', { kind: t(`ux.mailbox.kind.${name}`) });
  return <Card className="space-y-3">
    {rows.map((row, index) => <div key={index} className="flex items-end gap-2">
      <Field label={index ? t('ux.mailbox.words.next', { count: index + 1 }) : t('ux.mailbox.words.field')} className="min-w-0 flex-1">{props => <Input {...props} maxLength={254} value={row.text}
        onChange={event => setRows(current => current.map((old, other) => other === index ? { ...old, text: event.target.value } : old))} />}</Field>
      {rows.length > 1 && <Button aria-label={t('ux.mailbox.words.removeOne', { word: row.text })} onClick={() => remove(index)}><X size={16} aria-hidden /></Button>}
    </div>)}
    <p className="ux-small">{t('ux.mailbox.words.star')}</p>
    <TextButton icon={Plus} disabled={rows.length >= 128} onClick={() => setRows(current => [...current, { text: '', original: undefined }])}>{t('ux.mailbox.words.add')}</TextButton>
    {problem && changed && <Notice tone="warn">{problem}</Notice>}
    <Actions>
      {rows.length === 1 && !!initial.length && <Button onClick={() => setLast(true)}>{t('ux.mailbox.words.remove')}</Button>}
      <Button variant="primary" disabled={!changed || !!problem} disabledReason={problem || t('ux.sources.unchanged')} onClick={() => setChecking(true)}>{t('ux.manual.check')}</Button>
    </Actions>
    <ConfirmDialog open={last} onOpenChange={setLast} title={t('ux.mailbox.words.last.ask')} description={<span className="text-warn">{t('ux.mailbox.words.last.text', { kind: t(`ux.mailbox.kind.${name}`) })}</span>}
      confirmLabel={t('ux.mailbox.words.remove')} onConfirm={() => { setLast(false); setRows([]); setChecking(true); }} />
    {checking && <DraftEditor title={title} base={config} input={patterns} dirty={changed} plan={() => ({ config: patchWords(config, owner, { ...stored, [list]: patterns }) })} onClose={() => setChecking(false)} onSaved={() => setChecking(false)}>
      <p>{patterns.length ? t('ux.mailbox.words.summary', { words: patterns.map(shownWord).join(', ') }) : t('ux.mailbox.words.summaryNone')}</p>
    </DraftEditor>}
  </Card>;
}

/** A stored title that only means "free": nothing is derived without a deliberate choice. */
export function AssignPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { loading, config, owner } = useOwner();
  const word = params.get('word') ?? '';
  const [meaning, setMeaning] = useState('');
  const [checking, setChecking] = useState(false);
  if (loading) return <>{back()}<Spinner /></>;
  if (!config || !owner || !openTitles(owner).includes(word)) return <>{back()}<PageHead title={t('ux.mailbox.assign.done')} sub={t('ux.mailbox.assign.done.text')} /></>;
  const { lists, keys } = wordLists(owner);
  return <>
    {back()}
    <PageHead title={t('ux.mailbox.assign.title', { word })} sub={t('ux.mailbox.assign.page')} />
    <ReadOnlyNotice what={t('ux.mailbox.words')} />
    <Card className="space-y-3">
      <Field label={t('ux.mailbox.assign.meaning')}>{props => <Select {...props} value={meaning} onChange={event => setMeaning(event.target.value)}>
        <option value="">{t('ux.mailbox.assign.keep')}</option>
        {Object.values(SLUGS).filter(([list]) => keys.includes(list)).map(([list, name]) => <option key={list} value={list}>{t(`ux.mailbox.kind.${name}`)}</option>)}
      </Select>}</Field>
      <Actions>
        <ButtonLink to={HOME}>{t('common.cancel')}</ButtonLink>
        <Button variant="primary" disabled={!meaning} disabledReason={t('ux.sources.unchanged')} onClick={() => setChecking(true)}>{t('ux.manual.check')}</Button>
      </Actions>
    </Card>
    {checking && <DraftEditor title={t('ux.mailbox.assign.title', { word })} base={config} input={meaning} dirty
      plan={() => ({ config: patchWords(config, owner, { ...lists, [meaning]: [...lists[meaning as ListKey], word] }) })}
      onClose={() => setChecking(false)} onSaved={() => void navigate(HOME)}>
      <p>{t('ux.mailbox.assign.summary', { word, kind: t(`ux.mailbox.kind.${Object.values(SLUGS).find(([list]) => list === meaning)?.[1]}`) })}</p>
    </DraftEditor>}
  </>;
}
