import { Badge } from '@/components/ui/badge';
import { KeyValue } from '@/components/ui/layout';
import type { PythonWorkerState } from '@/features/admin/operations';
import { hasTranslation, t } from '@/i18n';

const word = (kind: string, code: string) => hasTranslation(`isolation.${kind}.${code}`) ? t(`isolation.${kind}.${code}`) : code;

/** Level, reason and counter probes. Without an answer from the guard Python counts as locked. */
export function PythonProtection({ worker }: { worker?: PythonWorkerState }) {
  const level = worker?.level ?? 'locked';
  const probes = Object.entries(worker?.probes ?? {});
  // Why the higher level was not reached. The chosen level itself is explained by its reason.
  const missed = level === 'basic' ? worker?.attempts.find(attempt => attempt.level === 'full') : undefined;
  return <>
    <Badge tone={level === 'locked' ? 'warn' : 'ok'}>{t(`isolation.level.${level}`)}</Badge>
    <p>{t(level === 'locked' ? 'isolation.locked' : 'isolation.open')}</p>
    <p className="text-sm text-muted">{word('reason', worker?.reason ?? 'not_running')}</p>
    {missed && <p className="text-sm text-muted">{word('missed', missed.reason)}</p>}
    {level !== 'locked' && <KeyValue items={[
      { label: t('isolation.mechanisms'), value: [
        worker?.profile.seccomp && 'seccomp', worker?.profile.landlock_abi && 'Landlock', worker?.profile.cgroup && 'cgroup v2',
      ].filter(Boolean).join(', ') },
    ]} />}
    {probes.length > 0 && <KeyValue items={probes.map(([name, passed]) => ({
      label: word('probe', name), value: t(passed ? 'isolation.stopped' : 'isolation.escaped'),
    }))} />}
  </>;
}
