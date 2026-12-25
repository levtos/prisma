import { describe, expect, it, vi } from 'vitest';
import de from './de.json';
import en from './en.json';
import { readableName } from '@/features/ask/shipped';
import { hasTranslation, missingTexts, t } from './index';
import { codeLabel, fieldLabel, validationLabel } from './codes';

describe('German platform vocabulary', () => {
  it('uses German labels for reasons, statuses, freshness and fields', () => {
    expect(codeLabel('state_unknown')).toContain('keinen gültigen Zustand');
    expect(codeLabel('event_stateful')).toBe('bis zur nächsten Änderung');
    expect(codeLabel('false')).toBe('Nein');
    expect(fieldLabel('Type Version')).toBe('Vorlagen-Version');
    expect(codeLabel('future_platform_code')).toBe('unbekannt');
  });
  it('interpolates structured validation metadata without server prose', () => {
    expect(validationLabel({ code: 'input_type_mismatch', path: '/contracts/0/inputs/0/ref', object_id: 'fixture.a', message: 'opaque server prose', parameters: { source: 'source.a', input: 'temperature', actual: 'text', expected: 'number', expectedUnit: '°C' } })).toBe('Quelle source.a liefert Text (keine Einheit); die Verknüpfung temperature braucht Zahl (°C). Wähle eine Quelle mit passendem Datentyp und passender Einheit.');
  });
  it('keeps an English catalog prepared and fails loudly for missing keys', () => {
    expect(en).toEqual({ 'alpha9.category.openings': 'Openings', 'alpha9.category.time': 'Time, day and sun' });
    expect(hasTranslation('common.unknownCode')).toBe(true);
    // #345: loud in the console and in every test, but a page never breaks because of one word.
    const complaint = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(t('missing.test.key')).toBe('Dafür fehlt mir noch ein Wort');
    expect(complaint).toHaveBeenCalledWith('Missing translation: missing.test.key');
    expect([...missingTexts]).toEqual(['missing.test.key']); missingTexts.clear(); complaint.mockRestore();
    expect(Object.values(de).every((text) => typeof text === 'string')).toBe(true);
  });

  it('has a word for every input, setting and answer of the shipped templates (#345)', () => {
    const files = Object.values(import.meta.glob<string>('../../../examples/*.json', { query: '?raw', import: 'default', eager: true })).map(text => JSON.parse(text) as unknown);
    type Shipped = { type_id: string; inputs?: { name: string; label?: string }[]; parameter_schema?: Record<string, { label?: string }>; schema?: { fields: Record<string, unknown> } };
    const shipped = files.flatMap(file => (Array.isArray(file) ? file : (file as { definitions?: unknown[] }).definitions ?? []) as Shipped[]).filter(row => row.schema && !row.type_id.startsWith('test.'));
    const names = shipped.flatMap(row => [...(row.inputs ?? []).map(item => item.label ?? item.name), ...Object.entries(row.parameter_schema ?? {}).map(([name, item]) => item.label ?? name), ...Object.keys(row.schema!.fields)]);
    expect(names.length).toBeGreaterThan(300);
    expect([...new Set(names)].filter(name => /^[a-z0-9_]+$/.test(name) && !/^(discord|window_\d)$/.test(name) && !hasTranslation(`fields.${name}`) && fieldLabel(name) === readableName(name))).toEqual([]);
    expect(fieldLabel('lamp_12')).toBe('Lampe 12'); expect(fieldLabel('Eigener Name')).toBe('Eigener Name');
  });
});
