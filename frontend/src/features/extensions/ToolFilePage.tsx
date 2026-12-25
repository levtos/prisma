import { useParams } from 'react-router';
import { Notice, Spinner } from '@/components/ui/layout';
import { Actions, BackLink, ButtonLink } from '@/components/ui/blocks';
import { t } from '@/i18n';
import { refusalText } from './server';
import { ToolEditor, ToolSteps } from './ToolEditor';
import { ToolChain, ToolEffects, ToolSwitch } from './ToolPlan';
import { ToolReal } from './ToolReal';
import { ToolText } from './ToolText';
import { ToolTry, ToolWhy } from './ToolTry';
import { draftPath } from './tools';
import { useToolFile } from './useToolFile';

function File({ kind, fileKey, part }: { kind: 'file' | 'draft'; fileKey: string; part?: string }) {
  const file = useToolFile(kind, fileKey);
  if (file.query.isError || file.overview.isError) return <>
    <BackLink to="/tools">{t('ux.tools.title')}</BackLink>
    <Notice tone="bad">{refusalText(file.query.error ?? file.overview.error)}</Notice>
    {/* A half-finished draft has no fields yet, but always its text. */}
    {kind === 'draft' && !file.overview.isError && <Actions><ButtonLink primary to={draftPath(fileKey, 'text')}>{t('ux.tools.text.title')}</ButtonLink></Actions>}
  </>;
  if (!file.document || !file.schema || !file.overview.data) return <Spinner />;
  switch (part) {
    case 'steps': return <ToolSteps file={file} />;
    case 'try': return <ToolTry key="try" file={file} />;
    case 'real': return <ToolReal file={file} />;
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
  if (part === 'text') return <ToolText key={`${kind}/${fileKey}`} kind={kind === 'draft' ? 'draft' : 'file'} fileKey={fileKey} />;
  return <File key={`${kind}/${fileKey}`} kind={kind === 'draft' ? 'draft' : 'file'} fileKey={fileKey} part={part} />;
}
