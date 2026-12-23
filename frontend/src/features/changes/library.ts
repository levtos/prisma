import { api } from '@/lib/api';

export interface ExtensionVersion { id: string; version: number; name: string; kind?: string }
export interface Library { versions: ExtensionVersion[]; contracts: { id: string; name: string; version: number }[] }

/** The same management calls the blueprint page uses; reading unless the action says otherwise. */
export const extensions = <T,>(action: string, body: unknown = {}) => api<T>('management/extensions/v1/' + action, { method: 'POST', body });

export const NONE_KEY = { tool: 'ux.changes.versions.noTools', blueprint: 'ux.changes.versions.noBlueprints' } as const;
