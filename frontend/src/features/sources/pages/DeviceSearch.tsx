import { readableName } from '@/features/ask/shipped';
import { useState } from 'react';
import { DoorClosed, Grid2x2, Radio, Thermometer } from 'lucide-react';
import { useParams } from 'react-router';
import { BackLink, Card, PageHead, Row, Rows, SearchField } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { ReadOnlyNotice } from '@/features/authoring/DraftBar';
import { asArray, asObject, str } from '@/features/authoring/model';
import { sourceHref } from '@/features/authoring/ObjectReadLinks';
import { t } from '@/i18n';
import { isObject } from '@/lib/json';
import type { HaEntity } from '@/lib/types';
import { deviceValue } from '../DeviceWizard';
import { presetFor } from '../devicePlan';
import { SourceMigrationDialog } from '../SourceMigrationDialog';
import { useSources } from './useSources';

const SHOWN = 40;

function describe(entity: HaEntity) {
  const preset = presetFor(entity);
  const door = ['door', 'garage_door'].includes(entity.device_class ?? '');
  const on = ['on', 'true', 'open'].includes(entity.current_value ?? '');
  const off = ['off', 'false', 'closed'].includes(entity.current_value ?? '');
  const place = entity.current_value === 'home' ? t('ux.device.home') : entity.current_value === 'not_home' ? t('ux.device.away') : '';
  const value = preset === 'contact' && (on || off) ? t(on ? 'ux.sources.open' : 'ux.sources.closed') : place || deviceValue(entity);
  return {
    kind: preset === 'other' ? '' : t(`ux.device.kind.${preset}`),
    icon: preset === 'contact' ? door ? DoorClosed : Grid2x2 : preset === 'temperature' ? Thermometer : Radio,
    value: value.charAt(0).toLocaleUpperCase('de') + value.slice(1),
  };
}

/** "Gerät suchen": another device for an existing source. Nothing changes before the check. */
export default function DeviceSearchPage() {
  const { sourceId = '' } = useParams();
  const { config, loading, items, ha } = useSources();
  const [search, setSearch] = useState('');
  const [chosen, setChosen] = useState('');
  const item = items.find(entry => entry.id === sourceId);
  // A connection that reads one attribute only fits devices that have it.
  const attribute = str(asObject(asArray(config?.bindings).filter(isObject).find(binding => binding.binding_id === item?.bindingId)?.adapter).ha_attribute);
  const needle = search.trim().toLocaleLowerCase('de');
  const found = ha.entities.filter(entity => !attribute || entity.attributes.includes(attribute)).map(entity => ({ entity, ...describe(entity) }))
    .filter(row => !needle || `${row.entity.display_name} ${row.entity.area_name ?? ''} ${row.kind}`.toLocaleLowerCase('de').includes(needle));
  return <>
    <BackLink to={sourceHref(sourceId)}>{item?.name ?? t('ux.sources.tab.mine')}</BackLink>
    <PageHead title={t('ux.device.title')} sub={t('ux.device.sub')} />
    <ReadOnlyNotice what={t('features.sources.SourcesPage.sources_bindings_613cff')} />
    {loading || ha.isPending ? <Spinner /> : !item ? <PageHead title={t('ux.sources.gone')} sub={t('ux.sources.gone.text')} /> : <>
      <SearchField label={t('ux.device.search')} value={search} onChange={event => setSearch(event.target.value)} />
      <div className="mt-6">
        {ha.isError ? <Card><p role="alert" className="text-warn">{t('ux.sources.checkFailed')}</p></Card>
          : !found.length ? <p className="ux-small">{t('ux.device.none')}</p>
          : <Rows>{found.slice(0, SHOWN).map(({ entity, kind, icon, value }) => {
            const current = entity.entity_id === item.entityId;
            return <Row key={entity.entity_id} icon={icon} title={readableName(entity.display_name)}
              sub={[kind, entity.area_name, value, current && t('ux.device.current')].filter(Boolean).join(' · ')}
              onClick={current ? undefined : () => setChosen(entity.entity_id)} />;
          })}</Rows>}
        {found.length > SHOWN && <p className="ux-small mt-3">{t('ux.device.more', { count: found.length - SHOWN })}</p>}
      </div>
    </>}
    {chosen && <SourceMigrationDialog sourceId={sourceId} entity={chosen} entityOnly onClose={() => setChosen('')} />}
  </>;
}
