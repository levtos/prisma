import { Ban, CheckCircle2, CircleHelp, FileText, TriangleAlert } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Tip } from '@/components/ui/controls';
import type { Envelope } from '@/lib/types';
import { contractState } from './presentation';

export function ContractStateChip({ envelope, enabled, draftOnly, stale }: { envelope: Envelope | null; enabled: boolean; draftOnly?: boolean; stale?: boolean }) {
  const state = contractState(envelope, enabled, draftOnly, stale);
  const Icon = { healthy: CheckCircle2, degraded: TriangleAlert, unknown: CircleHelp, off: Ban, draft: FileText }[state.category];
  return <Tip label={state.hint}><span tabIndex={0} title={state.hint}><Badge tone={state.tone}><Icon size={14} aria-hidden="true" />{state.label}</Badge></span></Tip>;
}
