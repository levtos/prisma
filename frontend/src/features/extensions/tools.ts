import type { Overview } from './server';

/** Blueprints, helpers and shipped examples of the tools page, one row per file id. */
export interface Edition { target: string; version: number; uses: number }
export interface Entry {
  kind: 'blueprint' | 'tool';
  id: string;
  name: string;
  target: string;
  version: number;
  uses: number;
  description: string;
  example: string | null;
  /** Newest first. */
  versions: Edition[];
}
export interface Catalog { blueprints: Entry[]; tools: Entry[]; examples: Entry[] }

interface Found { target?: unknown; name: string; uses?: number; description?: string; example?: string | null }

const idOf = (target: string) => target.replace(/^tool:/, '').split('@')[0]!;
const versionOf = (target: string) => Number(target.split('@')[1]);

function grouped(kind: Entry['kind'], rows: Found[]): Entry[] {
  const found = new Map<string, Entry>();
  const seen = new Set<string>();
  const ordered = rows.filter((row): row is Found & { target: string } => typeof row.target === 'string')
    .sort((a, b) => versionOf(b.target) - versionOf(a.target));
  for (const row of ordered) {
    if (seen.has(row.target)) continue;
    seen.add(row.target);
    const id = idOf(row.target);
    const edition = { target: row.target, version: versionOf(row.target), uses: row.uses ?? 0 };
    const known = found.get(id);
    if (known) { known.versions.push(edition); known.uses += edition.uses; }
    else found.set(id, { kind, id, name: row.name, target: row.target, version: edition.version, uses: edition.uses, description: row.description ?? '', example: row.example ?? null, versions: [edition] });
  }
  return [...found.values()].sort((a, b) => a.name.localeCompare(b.name, 'de'));
}

export function catalog(overview: Overview): Catalog {
  const blueprints = grouped('blueprint', overview.versions.filter(row => row.kind !== 'tool'));
  const tools = grouped('tool', [...overview.versions.filter(row => row.kind === 'tool'), ...overview.library.tools]);
  const own = new Set(blueprints.map(row => row.id));
  const recipes = overview.library.recipes.map(row => ({ ...row, target: (row as { target?: string }).target ?? `${row.id}@${row.version}` }));
  return { blueprints, tools, examples: grouped('blueprint', recipes).filter(row => !own.has(row.id)) };
}

export const searched = (entries: Entry[], words: string): Entry[] => {
  const needle = words.trim().toLocaleLowerCase('de');
  return needle ? entries.filter(row => `${row.name} ${row.description}`.toLocaleLowerCase('de').includes(needle)) : entries;
};

export const filePath = (target: string, part = '') => `/settings/extensions/file/${encodeURIComponent(target)}${part ? `/${part}` : ''}`;
export const draftPath = (draftId: string, part = '') => `/settings/extensions/draft/${encodeURIComponent(draftId)}${part ? `/${part}` : ''}`;
