import { useEffect, useState } from 'react';
import { Navigate, useSearchParams } from 'react-router';
import SourceView from './SourceView';
import SourcesHome from './SourcesHome';

/** Parameters that belong to the technical editor; saved links keep working. */
const TECHNICAL = ['item', 'edit', 'new', 'move', 'deviations'];

export default function DevicesRoute() {
  const [params, setParams] = useSearchParams();
  const [calendar] = useState(() => params.get('add') === 'calendar');
  useEffect(() => {
    if (!params.has('add')) return;
    const next = new URLSearchParams(params); next.delete('add'); setParams(next, { replace: true });
  }, [params]);
  if (TECHNICAL.some(name => params.has(name))) return <Navigate replace to={{ pathname: '/sources/technical', search: `?${params}` }} />;
  const ids = params.getAll('source_id');
  if (ids.length === 1) return <SourceView sourceId={ids[0]!} />;
  return <SourcesHome add={calendar ? 'calendar' : undefined} />;
}
