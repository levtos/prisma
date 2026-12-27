import { lazy, Suspense, useState } from 'react';
import { flushSync } from 'react-dom';
import { createHashRouter, Navigate, RouterProvider, useLocation, type RouteObject } from 'react-router';
import { legacyTarget } from '@/lib/navigation';
import { RouteError } from '@/components/RouteError';
import { Shell } from '@/components/Shell';
import { PageLoading } from '@/components/PageLoading';
import { WorkingDocumentProvider } from '@/features/authoring/WorkingDocument';
import { EditorNavigationGuard } from '@/features/authoring/EditorGuard';
import { RestartRecovery } from '@/features/authoring/RestartRecovery';
import type { LiveStore } from '@/lib/live';
import { LiveProvider } from '@/lib/live-context';
import { CapabilitySchemaProvider } from '@/lib/schema-context';
import { SetupContext } from '@/lib/setup-context';
import { OverviewPage } from '@/features/overview/OverviewPage';

// Lets a filter field see its own address change at once (see useRouteFilters).
const applyNow = (change: () => unknown) => { flushSync(change); return undefined; };

const lazyPage = (load: () => Promise<{ default: React.ComponentType }>) => {
  const Page = lazy(load);
  return (
    <Suspense fallback={<PageLoading />}>
      <Page />
    </Suspense>
  );
};

/** Hash routing: the static Ingress server has no SPA fallback and an unknown URL prefix. */
function LegacyRoute() {
  const location = useLocation();
  return <Navigate replace to={legacyTarget(location.pathname, location.search)} state={location.state} />;
}

export function workbenchRoutes(onSetup: () => void): RouteObject[] {
  return [
    {
      path: '/',
      element: <EditorNavigationGuard><Shell onSetup={onSetup} /></EditorNavigationGuard>,
      errorElement: <RouteError />,
      children: [
        { index: true, element: <OverviewPage /> },
        { path: 'contracts/list/all', element: lazyPage(() => import('@/features/contracts/ContractsPage')) },
        { path: 'contracts/new/:step?', element: lazyPage(() => import('@/features/contracts/NewContractPage')) },
        { path: 'contracts/select/contract', element: <LegacyRoute /> },
        { path: 'contracts/view/:contractId/:part?', element: lazyPage(() => import('@/features/contracts/ContractDetailPage')) },
        { path: 'contracts/import/json', element: <LegacyRoute /> },
        // Expert area: a plain page at each address, the full tool one level down.
        { path: 'contracts/relations/graph', element: lazyPage(() => import('@/features/expert/RelationsPage')) },
        { path: 'contracts/relations/all', element: lazyPage(() => import('@/features/graph/GraphPage')) },
        { path: 'templates/own', element: lazyPage(() => import('@/features/expert/TemplatesHome')) },
        ...['all', 'built-in'].map(section => ({ path: `templates/${section}`, element: lazyPage(() => import('@/features/contracts/DefinitionsPage')) })),
        { path: 'templates/details/:typeId/:version', element: lazyPage(() => import('@/features/expert/TemplatePage')) },
        { path: 'templates/details/:typeId/:version/all', element: lazyPage(() => import('@/features/contracts/DefinitionDetailPage')) },
        { path: 'templates/details/:typeId/:version/flow', element: lazyPage(() => import('@/features/expert/FlowPage')) },
        ...(['source', 'contract'] as const).map(kind => ({ path: `${kind}s/rooms`, element: lazyPage(() => import('@/features/editorial/RoomsPage').then(page => ({ default: () => <page.default kind={kind} /> }))) })),
        { path: 'sources/devices', element: lazyPage(() => import('@/features/sources/pages/DevicesRoute')) },
        ...['technical', 'bindings', 'dependencies'].map(section => ({ path: `sources/${section}`, element: lazyPage(() => import('@/features/sources/SourcesPage')) })),
        { path: 'sources/catalogs/*', element: <LegacyRoute /> },
        { path: 'mediathek/:page?', element: lazyPage(() => import('@/features/catalog/mediathek/LibraryRoute')) },
        { path: 'mailbox/calendar/all', element: lazyPage(() => import('@/features/sources/MailboxCalendar')) },
        ...['mailbox/calendar', 'mailbox/calendar/:page', 'mailbox/calendar/words/:kind'].map(path => ({ path, element: lazyPage(() => import('@/features/mailbox/MailboxRoute')) })),
        { path: 'sources/freshness', element: lazyPage(() => import('@/features/sources/pages/FreshnessHome')) },
        { path: 'sources/freshness/all', element: lazyPage(() => import('@/features/sources/FreshnessPage')) },
        { path: 'sources/freshness/kind', element: lazyPage(() => import('@/features/sources/pages/FreshnessPages').then(pages => ({ default: pages.KindPage }))) },
        { path: 'sources/freshness/share', element: lazyPage(() => import('@/features/sources/pages/FreshnessPages').then(pages => ({ default: pages.SharePage }))) },
        { path: 'sources/freshness/rule/:templateId', element: lazyPage(() => import('@/features/sources/pages/FreshnessPages').then(pages => ({ default: pages.SharedRulePage }))) },
        { path: 'sources/freshness/source/:sourceId', element: lazyPage(() => import('@/features/sources/pages/FreshnessPages').then(pages => ({ default: pages.SourceRulePage }))) },
        ...(['link', 'needs', 'edit'] as const).map(kind => ({ path: `sources/${kind}/:sourceId`, element: lazyPage(() => import('@/features/sources/pages/LinkPage').then(page => ({ default: () => <page.default key={kind} kind={kind} /> }))) })),
        { path: 'sources/move/:sourceId', element: lazyPage(() => import('@/features/sources/pages/SourceActions').then(pages => ({ default: pages.MovePage }))) },
        { path: 'sources/assumed/:sourceId', element: lazyPage(() => import('@/features/sources/pages/AssumedPage')) },
        { path: 'sources/device/:sourceId', element: lazyPage(() => import('@/features/sources/pages/DeviceSearch')) },
  { path: 'sources/manual/:sourceId', element: lazyPage(() => import('@/features/sources/pages/SourceActions')) },
        { path: 'changes/drafts', element: lazyPage(() => import('@/features/changes/DraftsHome')) },
    { path: 'changes/versions', element: lazyPage(() => import('@/features/changes/VersionsHome')) },
    { path: 'changes/versions/compare', element: lazyPage(() => import('@/features/changes/ComparePage')) },
    { path: 'changes/versions/:kind/:id', element: lazyPage(() => import('@/features/changes/ObjectVersions')) },
    { path: 'changes/versions/:kind/:id/switch', element: lazyPage(() => import('@/features/changes/SwitchPage')) },
    // The full lists with every function, reached through „Alle Einstellungen“.
    { path: 'changes/waiting/:pendingId?/:part?', element: lazyPage(() => import('@/features/extensions/WaitingPage')) },
    { path: 'changes/ai/:requestId?/:part?', element: lazyPage(() => import('@/features/extensions/AiPage')) },
    ...['drafts', 'versions'].map(section => ({ path: `changes/all/${section}`, element: lazyPage(() => import('@/features/registry/RegistryPage')) })),
        { path: 'changes/transfer', element: <LegacyRoute /> },
        { path: 'import-export', element: lazyPage(() => import('@/features/changes/FilesPage')) },
        { path: 'import-export/read', element: lazyPage(() => import('@/features/registry/ImportExportPage')) },
        { path: 'catalog-care', element: lazyPage(() => import('@/features/expert/CarePage')) },
        { path: 'catalog-care/catalogs', element: lazyPage(() => import('@/features/sources/SourcesPage')) },
        { path: 'catalog-care/titles/:page?', element: lazyPage(() => import('@/features/catalog/pages/CatalogRoute')) },
        { path: 'catalog-care/all', element: lazyPage(() => import('@/features/catalog/CatalogPage')) },
        { path: 'catalog-care/classes', element: lazyPage(() => import('@/features/catalog/CatalogToolsPage')) },
        { path: 'catalog-care/title-sync', element: lazyPage(() => import('@/features/expert/TransferPage')) },
        { path: 'day-phase', element: lazyPage(() => import('@/features/dayphase/DayPhasePage')) },
        ...['edit', 'year', 'phases', 'people', 'date'].map(section => ({ path: `day-phase/${section}`, element: lazyPage(() => import('@/features/dayphase/DayPhasePage')) })),
        { path: 'settings/expert', element: lazyPage(() => import('@/features/settings/ExpertPage')) },
        { path: 'settings/appearance', element: lazyPage(() => import('@/features/settings/AppearancePage')) },
        { path: 'settings/appearance/colours/:id', element: lazyPage(() => import('@/features/settings/ColourPage')) },
        { path: 'settings', element: lazyPage(() => import('@/features/settings/SettingsHome')) },
        { path: 'settings/people', element: lazyPage(() => import('@/features/settings/PeoplePage')) },
        ...['system', 'system/output'].map(section => ({ path: `settings/${section}`, element: lazyPage(() => import('@/features/settings/StatusPage')) })),
        ...['installation', 'installation/storage', 'installation/link'].map(section => ({ path: `settings/${section}`, element: lazyPage(() => import('@/features/settings/SetupPages')) })),
        { path: 'settings/connections', element: lazyPage(() => import('@/features/settings/ConnectionsPage')) },
        { path: 'events', element: lazyPage(() => import('@/features/overview/EventsPage')) },
        { path: 'arrange', element: lazyPage(() => import('@/features/overview/ArrangePage')) },
        { path: 'attention', element: lazyPage(() => import('@/features/attention/AttentionPage')) },
        { path: 'jobs/:jobId?', element: lazyPage(() => import('@/features/jobs/JobsPage')) },
        { path: 'settings/catalog-care', element: lazyPage(() => import('@/features/catalog/CatalogPage')) },
        { path: 'changes/drafts/:draftId', element: lazyPage(() => import('@/features/changes/DraftView')) },
    { path: 'changes/drafts/:draftId/all', element: lazyPage(() => import('@/features/registry/DraftPage')) },
    { path: 'changes/drafts/:draftId/conflict', element: lazyPage(() => import('@/features/changes/ConflictPage')) },
        // The technical details behind the three pages above, and the two expert lists.
        ...['system/all', 'installation/all', 'connections/all', 'keys/all', 'log/all'].map(section => ({ path: `settings/${section}`, element: lazyPage(() => import('@/features/admin/AdminPage')) })),
        { path: 'settings/log', element: lazyPage(() => import('@/features/expert/LogPage')) },
        { path: 'settings/diagnostics', element: lazyPage(() => import('@/features/expert/DiagnosePage')) },
        { path: 'settings/diagnostics/all', element: lazyPage(() => import('@/features/diagnostics/DiagnosticsPage')) },
        { path: 'settings/diagnostics/evidence', element: lazyPage(() => import('@/features/expert/EvidencePage')) },
        { path: 'settings/diagnostics/storage', element: lazyPage(() => import('@/features/expert/StoragePage')) },
        { path: 'settings/diagnostics/restart', element: lazyPage(() => import('@/features/expert/RestartPage')) },
        { path: 'settings/notifications', element: lazyPage(() => import('@/features/admin/NotificationsPage')) },
        { path: 'settings/retention', element: lazyPage(() => import('@/features/admin/RetentionPage')) },
        { path: 'settings/keys/:access?', element: lazyPage(() => import('@/features/extensions/AccessPage')) },
        { path: 'tools', element: lazyPage(() => import('@/features/extensions/ToolsPage')) },
        { path: 'tools/new', element: lazyPage(() => import('@/features/extensions/ToolNewPage')) },
        { path: 'tools/usable', element: lazyPage(() => import('@/features/extensions/UsablePage')) },
        { path: 'tools/changes/:requestId?/:part?', element: lazyPage(() => import('@/features/extensions/OwnChangesPage')) },
        { path: 'tools/limits', element: lazyPage(() => import('@/features/extensions/LimitsPage')) },
        { path: 'tools/:kind/:fileKey/:part?', element: lazyPage(() => import('@/features/extensions/ToolFilePage')) },
        { path: 'settings/operations', element: lazyPage(() => import('@/features/expert/OperatingPage')) },
        { path: 'settings/operations/all', element: lazyPage(() => import('@/features/admin/OperationsPage')) },
        { path: 'settings/diagnostics/system-state', element: lazyPage(() => import('@/features/diagnostics/SystemStatePage')) },
        ...['contracts', 'contracts/:contractId', 'definitions', 'definitions/:typeId/:version', 'sources', 'registry', 'registry/drafts/:draftId', 'graph', 'diagnostics', 'admin', 'settings/extensions', 'settings/extensions/:kind/:fileKey/:part?'].map(path => ({ path, element: <LegacyRoute /> })),
        { path: '*', element: <OverviewPage /> },
      ],
    },
  ];
}

export function Workbench({ onSetup, live }: { onSetup: () => void; live?: LiveStore }) {
  const [router] = useState(() => createHashRouter(workbenchRoutes(onSetup)));
  return (
    <LiveProvider store={live}>
      <SetupContext.Provider value={onSetup}>
        <CapabilitySchemaProvider>
          <WorkingDocumentProvider>
            <RestartRecovery />
            <RouterProvider router={router} flushSync={applyNow} />
          </WorkingDocumentProvider>
        </CapabilitySchemaProvider>
      </SetupContext.Provider>
    </LiveProvider>
  );
}
