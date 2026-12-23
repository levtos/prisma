import { useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useWorkingDocument } from '@/features/authoring/WorkingDocument';
import { recoverActivation } from '@/features/registry/authoring';
import { api } from '@/lib/api';
import type { Draft } from '@/lib/types';

/**
 * Loads the draft of the address and makes it the working one, but never over
 * unsaved changes of another draft. An interrupted takeover is finished first.
 */
export function useOpenDraft(draftId: string) {
  const doc = useWorkingDocument();
  const server = useQuery({ queryKey: ['registry', 'drafts', draftId], queryFn: () => api<Draft>(`registry/drafts/${encodeURIComponent(draftId)}`), retry: false });
  useEffect(() => { void recoverActivation(draftId).then(result => { if (result) { doc.close(); void server.refetch(); } }).catch(() => undefined); }, [draftId]);
  const isOpen = doc.draft?.draft_id === draftId;
  const autoOpened = useRef<string | null>(null);
  useEffect(() => {
    if (isOpen) autoOpened.current = draftId;
    if (!isOpen && !doc.dirty && server.data && (server.data.lifecycle ?? 'open') === 'open' && autoOpened.current !== draftId) { autoOpened.current = draftId; doc.open(server.data); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, doc.dirty, server.data]);
  return { server, isOpen, blocked: !isOpen && doc.dirty };
}
