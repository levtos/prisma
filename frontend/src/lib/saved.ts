import { useSyncExternalStore } from 'react';

/** Remembers a confirmed save so that the page the user lands on can say so. */
let count = 0; let shown = 0;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach(listener => listener());

export function confirmSaved() { count += 1; shown = count; notify(); }
export function dismissSaved() { if (shown) { shown = 0; notify(); } }
export const useSaved = () => useSyncExternalStore(listener => { listeners.add(listener); return () => { listeners.delete(listener); }; }, () => shown);
