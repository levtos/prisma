import { useSyncExternalStore } from 'react';

/** Below this width the module rail becomes a dialog (Kaleido UX-01). */
export const WIDE_VIEWPORT = 901;

const subscribe = (listener: () => void) => { window.addEventListener('resize', listener); return () => window.removeEventListener('resize', listener); };
/** Width-based on purpose: the same rule in the Home Assistant frame, the browser and tests. */
export const useWideViewport = () => useSyncExternalStore(subscribe, () => window.innerWidth >= WIDE_VIEWPORT, () => true);
