import { t as uiText } from '@/i18n';
import { createContext, useContext, useEffect, useMemo, useRef, useSyncExternalStore, type ReactNode } from 'react';
import { createBrowserLive, LiveStore, type LiveSnapshot } from './live';
import { keys, refreshCatalogViews, refreshRevisionViews, useInfo } from './queries';
import type { RevisionRow } from './types';
import { useQueryClient } from '@tanstack/react-query';
import { browserSession } from './browser-session';

const LiveContext = createContext<LiveStore | null>(null);

/** Owns one WebSocket for the whole workbench; torn down with the provider. */
export function LiveProvider({ children, store }: { children: ReactNode; store?: LiveStore }) {
  const info = useInfo();
  const cache = useQueryClient();
  const installationId = useRef<string | undefined>(undefined);
  installationId.current = info.data?.installation_id;
  const live = useMemo(() => store ?? createBrowserLive(() => installationId.current), [store]);
  const session = useSyncExternalStore(browserSession.subscribe, browserSession.getSnapshot);
  const lastRecovery = useRef(session.recoveries);
  useEffect(() => {
    if (lastRecovery.current === session.recoveries) return;
    lastRecovery.current = session.recoveries;
    void cache.invalidateQueries({}, { cancelRefetch: false });
  }, [cache, session.recoveries]);
  useEffect(() => {
    let { catalogVersion, registryRevision } = live.getSnapshot();
    let catalogChanged = false;
    let revisionChanged = false;
    let pending: ReturnType<typeof setTimeout> | undefined;
    const unsubscribe = live.subscribe(() => {
      const current = live.getSnapshot();
      catalogChanged ||= current.catalogVersion !== catalogVersion;
      revisionChanged ||= current.registryRevision !== null && current.registryRevision !== registryRevision;
      ({ catalogVersion, registryRevision } = current);
      if (pending || (!catalogChanged && !revisionChanged)) return;
      pending = setTimeout(() => {
        pending = undefined;
        const displayed = cache.getQueryData<RevisionRow>(keys.active)?.revision;
        if (revisionChanged && registryRevision !== displayed) {
          void refreshRevisionViews(cache, 'both');
        } else if (catalogChanged) {
          void refreshCatalogViews(cache);
        }
        catalogChanged = false;
        revisionChanged = false;
      }, 0);
    });
    return () => { unsubscribe(); if (pending) clearTimeout(pending); };
  }, [live, cache]);
  useEffect(() => {
    if (session.visible && !session.blocked) live.start(); else live.stop();
    return () => live.stop();
  }, [live, session.visible, session.blocked]);
  return <LiveContext.Provider value={live}>{children}</LiveContext.Provider>;
}

export function useLive(): LiveSnapshot {
  const store = useContext(LiveContext);
  if (!store) throw new Error(uiText("lib.live-context.liveprovider_fehlt_509518"));
  return useSyncExternalStore(store.subscribe, store.getSnapshot);
}
