import { Lock } from 'lucide-react';
import { useId, type ComponentProps } from 'react';
import { t } from '@/i18n';
import { Input } from './ui/form';

export function IdentityInput({ locked = false, contract = false, ...props }: ComponentProps<typeof Input> & {
  locked?: boolean;
  contract?: boolean;
}) {
  const hint = useId();
  if (!locked) return <Input {...props} />;
  return <div className="space-y-1">
    <Input {...props} readOnly onChange={undefined} aria-describedby={[props['aria-describedby'], hint].filter(Boolean).join(' ')} />
    <p id={hint} className="flex items-start gap-1.5 text-xs text-muted">
      <Lock size={14} className="shrink-0" aria-hidden="true" />
      {t(contract ? 'b40.identity.contract' : 'b40.identity.object')}
    </p>
  </div>;
}
