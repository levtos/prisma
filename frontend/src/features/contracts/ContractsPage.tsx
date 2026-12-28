import { ListFilter, Plus } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { StateCard } from '@/components/StateCard';
import { Actions, ButtonLink, Card, Grid, Hero, PageHead, Pill, Rows, SearchField, Section, Stack, TextButton, TextLink } from '@/components/ui/blocks';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Field, Select } from '@/components/ui/form';
import { Spinner } from '@/components/ui/layout';
import { askContract, askOrder, isInternal, type Asked } from '@/features/ask/ask';
import { useAsked } from '@/features/ask/useAsked';
import { typeName } from '@/features/ask/shipped';
import { reporterOf } from '@/features/ask/why';
import { theThing } from '@/features/ask/words';
import { asArray, asObject, str } from '@/features/authoring/model';
import { useAuthoringSource } from '@/features/authoring/useAuthoringSource';
import { useEditorial } from '@/features/editorial/Editorial';
import { CATEGORIES, categoryKeys, roomKey, type Category } from '@/features/editorial/model';
import { AskRow } from '@/features/overview/blocks';
import { useHaCatalog } from '@/features/sources/useHaCatalog';
import { t } from '@/i18n';
import { byPlace, collect } from '@/lib/byPlace';
import { isObject } from '@/lib/json';
import { useObjectStorage } from '@/lib/queries';
import { useRouteFilters } from '@/lib/route-filters';
import { cn } from '@/lib/utils';
import { sinceSentence } from '@/lib/when';
import { ORDERS, useListOrder, type ListOrder } from './listOrder';
import { ArrangeFilters, choiceOf, KeepFilter, sameChoice, useSavedFilters } from './savedFilters';
import { CONTRACT_CATEGORIES, contractSources, contractState, type ContractCategory } from './presentation';

interface Entry { item: Asked; saved: boolean; state: ContractCategory; room: string; roomName: string; category: Category; type: string; template: string; background: boolean; words: [string, string][] }
type Shown = Entry & { where: string };

/** All contracts as questions with their answers (UX §5.1). */
export default function ContractsPage() {
  const { asked, internal, contracts, config, live, now, pending } = useAsked();
  const authoring = useAuthoringSource(); const rows = useObjectStorage(); const editorial = useEditorial(); const navigate = useNavigate();
  const ha = useHaCatalog(asArray(config?.bindings).filter(isObject).some(binding => str(asObject(binding.adapter).kind).startsWith('ha_')));
  const { params, field, update } = useRouteFilters();
  const preset = params.get('filter') ?? '';
  const [query, setQuery] = field('q', '');
  const [room, setRoom] = field('room', '');
  const [category, setCategory] = field<Category | ''>('category', '');
  const [type, setType] = field('type', '');
  const [enabled] = field<'all' | 'on' | 'off'>('enabled', 'all');
  const [state, setState] = field<'all' | ContractCategory>('health', CONTRACT_CATEGORIES.includes(preset as ContractCategory) ? preset as ContractCategory : 'all');
  const [area, setArea] = field<'all' | 'home'>('area', 'all');
  const [order, setOrder] = useListOrder();
  const [filtering, setFiltering] = useState(false); const [arranging, setArranging] = useState(false); const own = useSavedFilters();
  const [picked, setPicked] = useState<string | null>(null);
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => { if (params.get('new') === '1') void navigate('/contracts/new', { replace: true }); }, [params, navigate]);
  useEffect(() => { if (params.get('focus') === 'search') search.current?.focus(); }, [params]);

  const entries = useMemo<Entry[]>(() => {
    const known = new Set(contracts.map(contract => str(contract.contract_id)));
    const drafts = rows || authoring.source !== 'draft' ? [] : asArray(authoring.config?.contracts).filter(isObject).filter(contract => !known.has(str(contract.contract_id)));
    const planned = drafts.map(contract => ({ ...askContract(contract, { config: authoring.config, live: null, now }), answer: t('ux.ask.draftOnly'), known: true }));
    return [...asked, ...internal, ...planned].map((item): Entry => {
      const contract = [...contracts, ...drafts].find(row => row.contract_id === item.id)!;
      const metadata = editorial.item({ kind: 'contract', id: item.id });
      const template = typeName(item.typeId, authoring.types.find(entry => entry.type_id === contract.type_id && entry.type_version === contract.type_version)?.displayName ?? '') || item.name;
      const sources = contractSources(item.id, config, ha.entities).map(source => source.name).join(', ');
      return { item, saved: known.has(item.id), template, type: item.typeId, category: metadata.category, room: roomKey(metadata.room), roomName: metadata.room.mode === 'none' ? '' : metadata.room.name, background: isInternal(contract),
        state: contractState(live.contracts?.[item.id] ?? null, item.enabled, planned.some(plan => plan.id === item.id)).category,
        words: [['', item.title], ['', item.name], [t('ux.contracts.template'), `${template} ${item.typeId}`], [t('alpha7.contract.source'), sources], [t('ux.contracts.area'), metadata.room.name]] };
    }).sort((a, b) => askOrder(a.item, b.item));
  }, [asked, internal, contracts, authoring.source, authoring.config, authoring.types, rows, now, editorial.data, config, ha.entities, live.contracts]);

  const term = query.trim().toLocaleLowerCase('de');
  const narrowed = !!(term || room || category || type || state !== 'all' || enabled !== 'all' || area !== 'all');
  const hits: Shown[] = entries.flatMap(entry => {
    const found = entry.words.find(([, word]) => word.toLocaleLowerCase('de').includes(term));
    const matchedId = term && entry.item.id.toLocaleLowerCase('de').includes(term);
    const fits = (!term || found || matchedId) && (!room || entry.room === room) && (!category || entry.category === category) && (!type || entry.type === type) && (state === 'all' || entry.state === state) && (enabled === 'all' || (enabled === 'on') === entry.item.enabled) && (area === 'all' || entry.item.group === 'home') && (!entry.background || !!term || !!type);
    return fits ? [{ ...entry, where: matchedId && entry.saved ? t('ux.pluginId.hit', { id: entry.item.id }) : term && found ? found[0] : '' }] : [];
  });
  const showAll = () => { update({ q: undefined, room: undefined, category: undefined, type: undefined, health: undefined, enabled: undefined, area: undefined, filter: undefined }); setFiltering(false); };
  const groups = sections(hits, order);
  const chosen = hits.find(entry => entry.item.id === picked) ?? hits.find(entry => entry.type === 'opening_zone.facts') ?? hits.find(entry => entry.item.group === 'home') ?? hits[0];
  const quick: [string, boolean, () => void][] = [
    ['all', !narrowed, showAll],
    ['needsYou', state === 'degraded', () => { showAll(); setState('degraded'); }],
    ['home', area === 'home', () => { showAll(); setArea('home'); }],
    ['sleep', category === 'sleep_wake', () => { showAll(); setCategory('sleep_wake'); }],
  ];
  const choice = choiceOf({ q: query.trim(), room, category, type, health: state, enabled, area });
  const active = [room, category, type, state !== 'all', enabled !== 'all'].filter(Boolean).length;
  const create = (className: string) => <ButtonLink to="/contracts/new" primary icon={Plus} className={className}>{t('ux.contracts.new')}</ButtonLink>;
  const roomOptions = [...new Map(entries.filter(entry => entry.roomName).map(entry => [entry.room, entry.roomName])).entries()].sort((a, b) => a[1].localeCompare(b[1], 'de'));
  const templates = [...new Map(entries.map(entry => [entry.type, entry.template])).entries()].sort((a, b) => a[1].localeCompare(b[1], 'de'));

  return <>
    <PageHead title={t('ux.contracts.title')} sub={t('ux.contracts.sub')} action={<span className="max-sm:hidden">{create('')}</span>} />
    <div className="flex gap-2.5">
      <SearchField ref={search} label={t('ux.contracts.search')} value={query} onChange={event => setQuery(event.target.value)} />
      <Button aria-haspopup="dialog" onClick={() => setFiltering(true)}><ListFilter size={18} strokeWidth={1.75} aria-hidden="true" />{active ? t('ux.contracts.filterActive', { count: active }) : t('ux.contracts.filter')}</Button>
    </div>
    {create(cn('mt-3 w-full sm:hidden'))}
    <Actions className="ux-wide mt-3"><span role="group" aria-label={t('ux.contracts.quick')} className="contents">{quick.map(([key, pressed, select]) => <Pill key={key} pressed={pressed} onClick={select}>{t(`ux.contracts.${key}`)}</Pill>)}{own.items.map(item => <Pill key={item.id} pressed={sameChoice(item.filter, choice)} onClick={() => { showAll(); update(item.filter); }}>{item.name}</Pill>)}</span><TextLink to="/contracts/rooms">{t('ux.rooms.title')}</TextLink>{own.items.length > 0 && <TextButton onClick={() => setArranging(true)}>{t('ux.filters.arrange')}</TextButton>}</Actions>
    <div className="mt-6 max-[900px]:mt-4">
      {pending || authoring.loading && !entries.length ? <Card><Spinner /></Card>
        : !entries.length ? <StateCard title={t('ux.state.empty.title')} text={t('ux.state.empty.text')} note={t('ux.state.empty.note')}><ButtonLink to="/contracts/new" primary>{t('ux.contracts.new')}</ButtonLink></StateCard>
          : !hits.length ? <StateCard title={t('ux.contracts.nothing')} text={t('ux.contracts.nothing.sub')} note={t('ux.contracts.nothing.note')} live><Button variant="primary" onClick={showAll}>{t('ux.contracts.showAll')}</Button></StateCard>
            : <Grid>
              <Stack>
                {narrowed && <p className="ux-small" role="status">{term ? t('ux.contracts.hits', { query: query.trim(), count: hits.length }) : t('ux.contracts.hitsPlain', { count: hits.length })}</p>}
                {groups.map(([name, list]) => list.length > 0 && <Section key={name} title={name}><Rows>{list.map(entry => <div key={entry.item.id} onMouseEnter={() => setPicked(entry.item.id)} onFocus={() => setPicked(entry.item.id)}>
                  <AskRow item={entry.item} name sub={entry.where ? t('ux.contracts.foundIn', { name: entry.item.name, where: entry.where }) : undefined} selected={entry === chosen} />
                </div>)}</Rows></Section>)}
              </Stack>
              {chosen && <Answer entry={chosen} reporter={reporterOf(chosen.item.id, { config, live: live.contracts }, ha.entities)?.name} now={now} />}
            </Grid>}
    </div>
    <Dialog open={filtering} onOpenChange={setFiltering} title={t('ux.contracts.filterTitle')} footer={<><Button onClick={showAll}>{t('ux.contracts.showAll')}</Button><Button variant="primary" onClick={() => setFiltering(false)}>{hits.length === 1 ? t('ux.contracts.seeOne') : hits.length ? t('ux.contracts.seeCount', { count: hits.length }) : t('ux.contracts.seeHits')}</Button></>}>
      <div className="grid gap-4">
        <Field label={t('ux.contracts.area')}>{props => <Select {...props} value={room} onChange={event => setRoom(event.target.value)}><option value="">{t('ux.contracts.areaAll')}</option>{roomOptions.map(([key, name]) => <option key={key} value={key}>{name}</option>)}<option value="none">{t('ux.contracts.noArea')}</option></Select>}</Field>
        <Field label={t('ux.contracts.state')}>{props => <Select {...props} value={state} onChange={event => update({ health: event.target.value === 'all' ? undefined : event.target.value, filter: undefined })}>{(['all', ...CONTRACT_CATEGORIES.filter(key => !rows || key !== 'draft')] as const).map(key => <option key={key} value={key}>{t(`ux.contracts.state.${key}`)}</option>)}</Select>}</Field>
        <Field label={t('ux.contracts.group')}>{props => <Select {...props} value={category} onChange={event => setCategory(event.target.value as Category | '')}><option value="">{t('ux.contracts.groupAll')}</option>{CATEGORIES.map(key => <option key={key} value={key}>{t(`alpha9.category.${categoryKeys[key]}`)}</option>)}</Select>}</Field>
        <Field label={t('ux.contracts.template')}>{props => <Select {...props} value={type} onChange={event => setType(event.target.value)}><option value="">{t('ux.contracts.templateAll')}</option>{templates.map(([key, name]) => <option key={key} value={key}>{name}</option>)}</Select>}</Field>
        <Field label={t('ux.contracts.order')}>{props => <Select {...props} value={order} onChange={event => setOrder(event.target.value as ListOrder)}>{ORDERS.map(key => <option key={key} value={key}>{t(`ux.contracts.order.${key}`)}</option>)}</Select>}</Field>
        <KeepFilter choice={choice} onSaved={() => setFiltering(false)} />
      </div>
    </Dialog>
    {arranging && <ArrangeFilters onClose={() => setArranging(false)} />}
  </>;
}

/** "Du und dein Tag" first, helpers for the background last; in between as you chose. */
function sections(hits: Shown[], order: ListOrder): [string, Shown[]][] {
  const topic = (entry: Shown) => t(`alpha9.category.${categoryKeys[entry.category]}`);
  if (order === 'topics') return collect(hits, topic);
  const front = hits.filter(entry => !entry.background);
  const you = front.filter(entry => entry.item.group === 'you'); const rest = front.filter(entry => entry.item.group !== 'you');
  const home: [string, Shown[]][] = order === 'rooms'
    ? byPlace(rest, entry => entry.roomName, topic, { all: t('ux.contracts.home'), rest: t('ux.contracts.elsewhere') })
    : [[t('ux.contracts.home'), rest]];
  return [[t('ux.contracts.you'), you], ...home, [t('ux.contracts.background'), hits.filter(entry => entry.background)]];
}

/** The chosen answer next to the list; only wide screens have the room for it. */
function Answer({ entry: { item }, reporter, now }: { entry: Entry; reporter?: string; now: number }) {
  const href = `/contracts/view/${encodeURIComponent(item.id)}`;
  return <Card className="ux-wide sticky top-6">
    <p className="ux-small">{item.title}</p>
    <Hero sub={<>{item.since && sinceSentence(item.since, now)} {item.known && reporter && t('ux.why.reported', { name: theThing(reporter) })}</>}>{item.answer}</Hero>
    {item.also && <div><p className="ux-small">{item.also.question}</p><p className={item.also.unsure ? 'text-warn' : undefined}>{item.also.answer}</p></div>}
    <Actions><ButtonLink to={href}>{t('ux.contracts.open')}</ButtonLink><TextLink to={`${href}?why=1`}>{t('alpha7.contract.why')}</TextLink></Actions>
  </Card>;
}
