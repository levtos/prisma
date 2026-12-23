import { useMemo, useState } from 'react';
import { PageHead, Row, Rows, TextButton, TextLink } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { questionOf, answerField } from '@/features/ask/ask';
import { str } from '@/features/authoring/model';
import { contractTitle } from '@/features/contracts/presentation';
import { EvidenceDialog } from '@/features/diagnostics/EvidenceLookup';
import { itemTime } from '@/features/diagnostics/HistoryTab';
import { t } from '@/i18n';
import { describeError } from '@/lib/api';
import { isObject } from '@/lib/json';
import { useNow } from '@/lib/now';
import { useHistory } from '@/lib/queries';
import type { Envelope } from '@/lib/types';
import { whenLabel } from '@/lib/when';
import { reading, useSearched } from './diagnosis';

interface Known { key: string; title: string; reasons: string; since: string; evidence: string | null }

/** What Prisma knew at which time: the stored answers, unchanged ones folded together. */
export default function EvidencePage() {
  const now = useNow(60_000);
  const { config, found, hours } = useSearched();
  const [since] = useState(() => Date.now());
  const [evidence, setEvidence] = useState<string | null>(null);
  const id = found?.id ?? '';
  const history = useHistory('contracts', { contract_id: id, since: new Date(since - Number(hours) * 3_600_000).toISOString(), limit: 100 }, !!id);
  const rows = useMemo(() => {
    const out: Known[] = [];
    for (const item of history.data?.pages.flatMap(page => page.items) ?? []) {
      const at = itemTime(item);
      if (!found || !at) continue;
      // A stored entry without fields was never recorded completely; say so instead of guessing.
      const envelope = isObject(item.fields) ? item as unknown as Envelope : null;
      const seen = envelope ? reading(found.item, envelope, config, Date.parse(at)) : null;
      const title = seen?.asked.answer ?? t('ux.proof.notRecorded');
      const reasons = seen?.reasons.join(' · ') ?? '';
      const reference = envelope ? answerField(str(found.item.type_id), envelope)?.evidence[0] ?? null : null;
      const last = out.at(-1);
      // Newest first: an older entry with the same content moves the start of the run back.
      if (last && last.title === title && last.reasons === reasons) Object.assign(last, { since: at, evidence: reference ?? last.evidence });
      else out.push({ key: item.id, title, reasons, since: at, evidence: reference });
    }
    return out;
  }, [history.data, found, config]);
  return <>
    <PageHead title={t('ux.proof.title')} sub={found ? questionOf(found.item, { config }) ?? contractTitle(found.item, id) : t('ux.diag.noContract')} />
    {history.isError ? <Rows><Row title={t('ux.proof.failed')} sub={describeError(history.error)} /></Rows>
      : id && history.isPending ? <Spinner />
      : <Rows>
        {rows.length ? rows.map(row => <Row key={row.key} title={row.title} onClick={row.evidence ? () => setEvidence(row.evidence) : undefined}
          sub={t('ux.proof.since', { time: whenLabel(row.since, now), reason: row.reasons || t('ux.proof.complete') })} />) : <Row title={t('ux.proof.none')} />}
      </Rows>}
    <div className="ux-actions mt-4 gap-x-5">
      {history.hasNextPage && <TextButton disabled={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()}>{t('ux.happened.older')}</TextButton>}
      <TextLink to={`/settings/diagnostics/all?${new URLSearchParams({ tab: 'history', contract: id })}`}>{t('ux.settings.details')}</TextLink>
    </div>
    {evidence && <EvidenceDialog reference={evidence} onClose={() => setEvidence(null)} />}
  </>;
}
