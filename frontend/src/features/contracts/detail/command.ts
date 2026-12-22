import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api, ApiError } from '@/lib/api';
import { keys } from '@/lib/queries';
import { useLive } from '@/lib/live-context';
import type { CommandResult, Info } from '@/lib/types';
import { uncertainSave } from '@/lib/save-job';
import { uuid } from '@/lib/uuid';

export type CommandState = 'idle' | 'busy' | 'done' | 'rejected' | 'unclear' | 'failed';
/** Sends one command without arguments. A lost answer is looked up by its id and never sent again. */
export function useCommand(contractId: string, command: string) {
  const client = useQueryClient(); const live = useLive();
  const [state, setState] = useState<CommandState>('idle'); const [id, setId] = useState('');
  const settle = (result: CommandResult) => setState(result.status === 'accepted' ? 'done' : 'rejected');
  const send = async () => {
    const next = uuid(); setId(next); setState('busy');
    try {
      // The server clock counts: issued_at must not lie in its future, valid_until is exclusive.
      const issued = Date.parse((await client.fetchQuery({ queryKey: keys.info, queryFn: () => api<Info>('info'), staleTime: 0 })).server_time);
      settle(await api<CommandResult>('commands', { method: 'POST', body: { command_id: next, contract_id: contractId, command, args: {}, origin: { kind: 'workbench', actor: 'admin', client_name: 'wuschel-workbench' },
        issued_at: new Date(issued).toISOString(), valid_until: new Date(issued + 30_000).toISOString(), ...(live.registryRevision ? { expected_registry_revision: live.registryRevision } : {}) } }));
    } catch (failure) { setState(uncertainSave(failure) ? 'unclear' : 'failed'); }
  };
  const check = async () => {
    setState('busy');
    try { settle(await api<CommandResult>(`commands/${encodeURIComponent(id)}`)); }
    catch (failure) { setState(failure instanceof ApiError && failure.status === 404 ? 'failed' : 'unclear'); }
  };
  return { state, send, check, reset: () => setState('idle') };
}
