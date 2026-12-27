import { Copy } from 'lucide-react';
import { useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { t } from '@/i18n';
import { copyText } from '@/lib/copyText';

export function PluginId({ id }: { id: string }) {
  const value = useRef<HTMLElement>(null);
  const [copied, setCopied] = useState<boolean>();
  return <div className="ux-small flex min-w-0 flex-wrap items-center gap-x-2">
    <span>{t('ux.pluginId.label')}</span>
    <code ref={value} className="min-w-0 select-all [overflow-wrap:anywhere]">{id}</code>
    <Button variant="ghost" size="sm" onClick={async () => setCopied(await copyText(id, value.current))}>
      <Copy size={16} aria-hidden="true" />{t('ux.access.once.copy')}
    </Button>
    {copied !== undefined && <span role="status">{t(copied ? 'ux.access.once.copied' : 'ux.pluginId.failed')}</span>}
  </div>;
}
