import { Navigate, useLocation, useParams, useSearchParams } from 'react-router';
import { ButtonLink, Card, Grid, Hero, PageHead, Row, Rows, Section, Stack, TextLink } from '@/components/ui/blocks';
import { Spinner } from '@/components/ui/layout';
import { questionOf, questionOfType } from '@/features/ask/ask';
import { asArray, asObject, str } from '@/features/authoring/model';
import { contractHref, ObjectReadBack } from '@/features/authoring/ObjectReadLinks';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { TakeCopy } from '@/features/contracts/TakeCopy';
import { contractTitle } from '@/features/contracts/presentation';
import { t } from '@/i18n';
import { isObject } from '@/lib/json';
import { useCapabilities } from '@/lib/queries';
import { answersOf, joinWords, templateList, templatePath } from './templates';

/**
 * One template in everyday words: its question, what it can answer and who uses it.
 * Editing, inputs and versions stay on the full page one level down.
 */
export default function TemplatePage() {
  const { typeId = '', version = '' } = useParams();
  const [params] = useSearchParams();
  // The way back travels in the location state, so both redirects hand it on.
  const { state } = useLocation();
  const src = useAuthoringSource(true);
  const caps = useCapabilities();
  const base = templatePath(typeId, version);
  // Saved links that name a part of the definition open the full page.
  if (params.has('tab')) return <Navigate to={`${base}/all?${params}`} state={state} replace />;
  if (src.loading || caps.isPending) return <Spinner />;
  const newest = templateList(src, caps.data).find(entry => entry.typeId === typeId);
  const definition = asArray(src.config?.definitions).filter(isObject).find(item => str(item.type_id) === typeId && String(item.type_version) === version) ?? null;
  const packageType = caps.data?.types.find(type => type.type_id === typeId && String(type.type_version) === version && !type.definition);
  if (!newest || (!definition && !packageType)) return <Navigate to={`${base}/all`} state={state} replace />;

  const template = { ...newest, version: Number(version), definition, fields: definition ? asObject(asObject(definition.schema).fields) : packageType!.schema.fields };
  const own = !template.shipped;
  const question = questionOfType(typeId);
  const answers = answersOf(template);
  const zone = typeId === 'opening_zone.facts';
  const contracts = asArray(src.config?.contracts).filter(isObject).filter(item => item.type_id === typeId && String(item.type_version) === version);
  const older = asArray(src.config?.contracts).filter(isObject).filter(item => item.type_id === typeId && Number(item.type_version) < Number(version)).length;
  const explain = zone ? t('ux.tpl.zone.rule') : answers.length ? t('ux.tpl.canAnswer', { answers: joinWords(answers) }) : t(own ? 'ux.tpl.ownRule' : 'ux.tpl.seeRule');

  return <>
    <ObjectReadBack />
    <PageHead title={template.name} sub={t(own ? 'ux.tpl.ownSub' : 'ux.tpl.shippedSub', { version })} />
    <Grid>
      <Card>
        <Hero as="h2" sub={explain}>{question ?? t('ux.tpl.answers')}</Hero>
        {zone && <Rows className="mt-3">
          <Row title={t('ux.tpl.zone.allClosed')} sub={t('ux.ask.zone.none')} />
          <Row title={t('ux.tpl.zone.missing')} sub={t('ux.ask.zone.unclear')} />
        </Rows>}
        <div className="ux-actions mt-4">
          {caps.data?.types.find(type => type.type_id === typeId && !type.definition)?.editable_copy
            ? <TakeCopy typeId={typeId} version={version} label={t('ux.tpl.copy')} />
            : <ButtonLink primary to={`${base}/all`}>{t(own ? 'ux.tpl.editRule' : 'ux.tpl.viewRule')}</ButtonLink>}
        </div>
      </Card>
      <Stack>
        <Rows>
          <Row title={t(own ? 'ux.tpl.editRule' : 'ux.tpl.viewRule')} to={`${base}/all`} />
          {isObject(definition?.machine) && <Row title={t('ux.flow.row')} to={`${base}/flow`} />}
          {definition && <Row title={t('ux.tpl.newVersion')} sub={older ? t(older === 1 ? 'ux.tpl.olderOne' : 'ux.tpl.olderMany', { count: older }) : undefined} to={`${base}/all`} />}
        </Rows>
        <Section title={t('ux.tpl.usedBy')}>
          <Rows>
            {contracts.length ? contracts.map(contract => {
              const id = str(contract.contract_id); const name = contractTitle(contract, id); const asked = questionOf(contract, { config: src.config });
              return <Row key={id} title={asked ?? name} sub={asked ? name : undefined} to={contractHref(id)} />;
            }) : <Row title={t('ux.tpl.unused')} />}
          </Rows>
        </Section>
      </Stack>
    </Grid>
    <p className="mt-4"><TextLink to={`${base}/all`}>{t('ux.settings.details')}</TextLink></p>
  </>;
}
