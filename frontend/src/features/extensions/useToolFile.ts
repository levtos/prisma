import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import { useOverview } from './server';
import { firstTrial, restructure, swapTool, type Context, type Data, type Leaf, type Schema, type ToolHead } from './structure';
import { useFields, type Fields } from './useFields';
import { catalog, draftPath, filePath } from './tools';
import type { FieldValue, FieldValues } from '@/components/field/model';

export interface FileView { document: Data; schema: Schema; python: boolean; draft_id?: string; edit_no?: number }
export type Binding = { contract_id: string; inputs?: Record<string, string>; settings?: Record<string, unknown>; name?: string };

const rearrange = (value: Data, path: (string | number)[], next: unknown) => restructure(value, path, next);
const show = (body: Data) => extensions<FileView>('show', { ...body, outline: true });

/** The tool files a blueprint names in its steps and attachments. */
function usedTools(document: Data | undefined): string[] {
  const compute = document?.compute as { steps?: Record<string, Data> } | undefined;
  const attach = (document?.attach ?? []) as Data[];
  return [...new Set([...Object.values(compute?.steps ?? {}), ...attach].map(row => row.use).filter((use): use is string => typeof use === 'string' && !!use))];
}

/** One blueprint or tool file, stored (`file`) or a draft, with everything its pages share. */
export function useToolFile(kind: 'file' | 'draft', key: string) {
  const client = useQueryClient();
  const overview = useOverview();
  const query = useQuery({ queryKey: ['extensions', 'file', kind, key], queryFn: () => show(kind === 'draft' ? { draft_id: key } : { target: key }), retry: false });
  const fields = useFields(query.data?.document, rearrange);
  const [now] = useState(() => new Date().toISOString().replace(/\.\d+Z$/, 'Z'));
  const [started, setStarted] = useState<Data>();
  if (!started && query.data) setStarted(firstTrial(query.data.document, now));
  const trial = useFields(started);
  const [bindings, setBindings] = useState<Binding[]>();
  // What you chose for a trial stays while you go back and change a step.
  const [real, setReal] = useState<FieldValues>({});
  const document = fields.value;
  const all = overview.data ? catalog(overview.data) : undefined;

  const refs = usedTools(document);
  const heads = useQueries({ queries: refs.map(ref => ({ queryKey: ['extensions', 'head', ref], queryFn: () => show({ target: `tool:${ref}` }), retry: false, staleTime: Infinity })) });
  const choice = (name: string, version: number) => t('ux.tools.edition', { name, version });
  const context: Context = {
    tools: (all?.tools ?? []).flatMap(entry => entry.versions.map(row => ({ value: row.target.replace(/^tool:/, ''), label: choice(entry.name, row.version) }))),
    blueprints: [...all?.blueprints ?? [], ...all?.examples ?? []].flatMap(entry => entry.versions.map(row => ({ value: row.target, label: choice(entry.name, row.version) }))),
    heads: Object.fromEntries(refs.flatMap((ref, index) => heads[index]?.data ? [[ref, heads[index]!.data!.document as unknown as ToolHead]] : [])),
  };

  const source = kind === 'draft' ? { draft_id: key, edit_no: query.data?.edit_no } : { target: key };
  /** What an action is about: the stored file, plus your changes if there are any. */
  const request = (): Data => fields.dirty ? { ...source, document } : source;

  /** A replaced tool takes over the assignments it understands. */
  const setLeaf = (leaf: Leaf, entered: FieldValue) => {
    const path = leaf.path;
    if (path[0] !== 'compute' || path[1] !== 'steps' || path.at(-1) !== 'use' || typeof entered !== 'string' || !entered) return fields.setLeaf(leaf, entered);
    const step = (document!.compute as { steps: Record<string, Data> }).steps[String(path[2])]!;
    void client.fetchQuery({ queryKey: ['extensions', 'head', entered], queryFn: () => show({ target: `tool:${entered}` }), staleTime: Infinity })
      .then(head => fields.change(path.slice(0, -1), swapTool(step, entered, head.document as unknown as ToolHead)))
      .catch(() => fields.setLeaf(leaf, entered));
  };

  const isTool = document?.kind === 'tool';
  const route = kind === 'draft' ? draftPath(key) : filePath(key);
  return { kind, key, route, overview, query, catalog: all, context, document, schema: query.data?.schema, python: !!query.data?.python, isTool,
    fields: { ...fields, setLeaf } as Fields, trial, now, source, request, bindings, setBindings, real, setReal };
}
export type ToolFile = ReturnType<typeof useToolFile>;
