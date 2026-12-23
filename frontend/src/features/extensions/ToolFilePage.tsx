import { useParams } from 'react-router';
import { Notice, Spinner } from '@/components/ui/layout';
import { BackLink } from '@/components/ui/blocks';
import { t } from '@/i18n';
import { refusalText } from './server';
import { ToolEditor, ToolSteps } from './ToolEditor';
import { ToolChain, ToolEffects, ToolSwitch } from './ToolPlan';
import { ToolTry, ToolWhy } from './ToolTry';
import { useToolFile } from './useToolFile';

function File({ kind, fileKey, part }: { kind: 'file' | 'draft'; fileKey: string; part?: string }) {
  const file = useToolFile(kind, fileKey);
  if (file.query.isError || file.overview.isError) return <>
    <BackLink to="/settings/extensions">{t('ux.tools.title')}</BackLink>
    <Notice tone="bad">{refusalText(file.query.error ?? file.overview.error)}</Notice>
  </>;
  if (!file.document || !file.schema || !file.overview.data) return <Spinner />;
  switch (part) {
    case 'steps': return <ToolSteps file={file} />;
    case 'try': return <ToolTry key="try" file={file} />;
    case 'more': return <ToolTry key="more" file={file} full />;
    case 'why': return <ToolWhy file={file} />;
    case 'effects': return <ToolEffects file={file} />;
    case 'switch': return <ToolSwitch file={file} />;
    case 'chain': return <ToolChain file={file} />;
    default: return <ToolEditor file={file} />;
  }
}

/** The pages of one file share what you have typed, so they live under one route. */
export default function ToolFilePage() {
  const { kind, fileKey = '', part } = useParams();
  return <File key={`${kind}/${fileKey}`} kind={kind === 'draft' ? 'draft' : 'file'} fileKey={fileKey} part={part} />;
}
