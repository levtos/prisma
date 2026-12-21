import { Link } from 'react-router';
import { t } from '@/i18n';
import { PageHeader, Panel } from '@/components/ui/layout';
import { EXPERT_TOOLS } from '@/lib/navigation';

/** Rarely needed tools in one place. "Expertenbereich" grants no extra rights (UX §10). */
export default function ExpertPage() {
  return <>
    <PageHeader title={t('expert.title')} description={t('expert.intro')} />
    <ul className="grid list-none gap-3 p-0 md:grid-cols-2 xl:grid-cols-3">
      {EXPERT_TOOLS.map(tool => <li key={tool.id}><Panel className="flex h-full flex-col gap-2 p-4">
        <h2 className="text-sm font-semibold">{tool.label}</h2>
        <p className="flex-1 text-sm text-muted">{tool.description}</p>
        <Link to={tool.to} aria-label={t('expert.openTool', { tool: tool.label })} className="inline-flex min-h-11 items-center text-sm font-medium text-accent underline underline-offset-2">{t('expert.open')}</Link>
      </Panel></li>)}
    </ul>
  </>;
}
