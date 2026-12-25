import { Cable, FileText } from 'lucide-react';
import { useState } from 'react';
import { BackLink, Card, Grid, PageHead, Row, Rows, SearchField, Section, Stack } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Notice, Spinner } from '@/components/ui/layout';
import { t } from '@/i18n';
import { sentence } from '@/features/ask/words';
import { stateWord } from '@/lib/valueText';
import { spoken } from './structure';
import { refusalText, shownValue } from './server';
import { partName, useUsable, type Usable } from './usable';

const STEP = 40;
const kindWord = (row: Usable) => row.type ? spoken(row.type) : t('ux.tools.usable.open');

/** The everyday word for a code such as a part of the day; the code itself is what a rule compares with. */
const wordOf = (row: Usable) => { const word = typeof row.value === 'string' && row.status !== 'unknown' ? stateWord(row.value) : null; return word && word !== row.value ? sentence(word) : null; };

function UsableRows({ rows, now }: { rows: Usable[]; now: number }) {
  const [shown, setShown] = useState(STEP);
  return <>
    <Rows>{rows.slice(0, shown).map(row => <Row key={row.ref} icon={row.kind === 'source' ? Cable : FileText} title={partName(row) || t('extensions.source')} sub={wordOf(row) ? <>{kindWord(row)} · {t('ux.tools.usable.raw')} <code>{String(row.value)}</code></> : kindWord(row)}
      value={row.enabled === false ? t('ux.tools.usable.off') : row.status === 'unknown' ? t('ux.tools.usable.unknown') : wordOf(row) ?? shownValue(row.value, now, row.unit)}
      to={row.kind === 'source' ? `/sources/devices?source_id=${encodeURIComponent(row.ref)}` : `/contracts/view/${encodeURIComponent(row.contract_id!)}`} />)}</Rows>
    {rows.length > shown && <Button onClick={() => setShown(shown + STEP)}>{t('ux.tools.usable.more', { count: rows.length - shown })}</Button>}
  </>;
}

/** Everything a rule or a tool can read, with what it says right now. */
export default function UsablePage() {
  const query = useUsable();
  const [words, setWords] = useState('');
  const [now] = useState(() => Date.now());
  const needle = words.trim().toLocaleLowerCase('de');
  const found = (query.data?.rows ?? []).filter(row => !needle || `${partName(row)} ${kindWord(row)}`.toLocaleLowerCase('de').includes(needle));
  const part = (kind: Usable['kind'], title: string, empty: string) => {
    const rows = found.filter(row => row.kind === kind);
    return <Section title={t('ux.tools.usable.group', { title, count: rows.length })}>{rows.length ? <UsableRows key={needle} rows={rows} now={now} /> : <Card><p>{needle ? t('ux.tools.noMatch') : empty}</p></Card>}</Section>;
  };
  return <>
    <BackLink to="/tools">{t('ux.tools.title')}</BackLink>
    <PageHead title={t('ux.tools.usable.title')} sub={t('ux.tools.usable.sub')} />
    {query.isError ? <Notice tone="bad">{refusalText(query.error)}</Notice> : !query.data ? <Spinner /> : <>
      <SearchField className="mb-4" label={t('ux.tools.usable.search')} value={words} onChange={event => setWords(event.target.value)} />
      <Grid>
        <Stack>{part('source', t('ux.tools.usable.sources'), t('ux.tools.usable.noSources'))}</Stack>
        <Stack>{part('contract', t('ux.tools.usable.answers'), t('ux.tools.usable.noAnswers'))}</Stack>
      </Grid>
    </>}
  </>;
}
