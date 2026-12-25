import { useQuery } from '@tanstack/react-query';
import { extensions } from '@/features/changes/library';
import { t } from '@/i18n';
import type { FieldChoice } from '@/components/field/model';

/** One value a rule can read: a source, or one answer of a contract, with what it says now. */
export interface Usable {
  ref: string; kind: 'source' | 'contract'; contract_id?: string; field?: string; name: string; enabled?: boolean;
  type: string | null; unit: string | null; value: unknown; status: string; at: string | null;
}
export const useUsable = (enabled = true) => useQuery({ queryKey: ['extensions', 'usable'], queryFn: () => extensions<{ rows: Usable[] }>('usable'), retry: false, enabled });

/** Which declared types an input of a file accepts. A source without a declared type may be tried anywhere. */
const FITS: Record<string, readonly string[]> = { boolean: ['bool'], number: ['number'], integer: ['number'], text: ['text', 'enum'], instant: ['timestamp'], list: ['object'], object: ['object'] };
export const fits = (port: string | undefined, row: Usable): boolean => !port || port === 'event' || row.type === null || (FITS[port] ?? []).includes(row.type);

const FIELD_KEYS = new Map([['value', 'ux.tools.usable.answer']]);
export const partName = (row: Usable): string => row.kind === 'source' ? row.name : t('ux.tools.usable.part', { name: row.name, part: FIELD_KEYS.has(row.field!) ? t(FIELD_KEYS.get(row.field!)!) : row.field! });

/** Every value that fits an input, as choices: sources first, then the answers of your contracts. */
export function usableChoices(rows: Usable[], port: string | undefined): FieldChoice[] {
  const seen = new Map<string, number>();
  return rows.filter(row => fits(port, row) && row.enabled !== false).map(row => {
    const label = partName(row) || t('extensions.source');
    const count = (seen.get(label) ?? 0) + 1;
    seen.set(label, count);
    return { value: row.ref, label: count > 1 ? t('extensions.sourceNumbered', { label, number: count }) : label };
  });
}
