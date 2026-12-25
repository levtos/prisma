import { useState } from 'react';
import type { FieldValue } from '@/components/field/model';
import { put, type Add, type Data, type Leaf, type Path } from './structure';

/**
 * Editing one nested value through labelled fields. What you typed is kept as
 * typed; the value behind it changes only when it can be read.
 */
export function useFields(saved: Data | undefined, rearrange: (value: Data, path: Path, next: unknown) => Data = (value, path, next) => put(value, path, next) as Data) {
  const [edited, setEdited] = useState<Data>();
  const [raw, setRaw] = useState<Record<string, FieldValue>>({});
  const value = edited ?? saved;
  const dirty = !!edited && JSON.stringify(edited) !== JSON.stringify(saved);
  return {
    value, raw, dirty,
    setLeaf(leaf: Leaf, entered: FieldValue) {
      setRaw(current => ({ ...current, [leaf.model.name]: entered }));
      const written = leaf.write(entered);
      // A required field may be empty while you type; the old value stays until a new one is readable.
      if (written === undefined && leaf.model.required) return;
      setEdited(current => put(current ?? saved!, leaf.path, written) as Data);
    },
    /** Adding or removing changes which field sits where, so typed text is taken from the value again. */
    change(path: Path, next: unknown) {
      setRaw({});
      setEdited(current => rearrange(current ?? saved!, path, next));
    },
    reset() { setRaw({}); setEdited(undefined); },
  };
}
export type Fields = ReturnType<typeof useFields>;

/** Where a new row goes and what it starts with; `key` is the chosen or typed name. */
export function addition(add: Add, key: string | undefined, named: (words: string) => string, tool?: string): { path: Path; value: unknown } {
  if (add.named) return { path: [...add.path, named(key!)], value: add.make(key, tool) };
  if (add.choices && typeof add.path.at(-1) !== 'number') return { path: [...add.path, key!], value: add.make(key) };
  return { path: add.path, value: add.make(key) };
}
