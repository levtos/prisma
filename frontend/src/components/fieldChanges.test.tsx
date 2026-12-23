import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { changeLines } from './changeLines';
import { FieldChanges } from './FieldChanges';

const link = (name: string, ref: string) => ({ name, ref });

it('describes a patched list as what is new, changed and gone instead of printing the whole list', () => {
  const before = [link('Dusche', 'quelle.a'), link('Fenster', 'quelle.b'), link('Tor', 'quelle.e')];
  const after = [link('Dusche', 'quelle.a'), link('Fenster', 'quelle.c'), link('Etagentür', 'quelle.d')];
  render(<FieldChanges changes={[{ field: 'inputs', before, after }]} name={ref => ref.toUpperCase()} />);
  expect(screen.getAllByRole('listitem')).toHaveLength(3);
  expect(screen.getByText('Etagentür → QUELLE.D')).toHaveTextContent('Neu verbunden');
  expect(screen.getByText('Fenster')).toHaveTextContent('QUELLE.B → QUELLE.C');
  expect(screen.getByText('Tor')).toHaveTextContent('Nicht mehr verbunden');
  expect(screen.queryByText(/"name"|Dusche/)).not.toBeInTheDocument();
});

it('names nested settings, swapped rules and plain values without any raw data', () => {
  const rules = [{ id: 'a', name: 'Feiertag', wake_time: null }, { id: 'b', name: 'Wochenende', wake_time: '09:00' }];
  expect(changeLines([{ field: 'enabled', before: true, after: false }])[0]!.text).toBe('An → Aus');
  expect(changeLines([{ field: 'parameters', before: { rules }, after: { rules: [rules[1], rules[0]] } }])).toEqual([{ label: 'Reihenfolge', text: 'Wochenende, Feiertag' }]);
  const changed = changeLines([{ field: 'parameters', before: { rules }, after: { rules: [rules[0], { ...rules[1], wake_time: '08:30' }] } }]);
  expect(changed).toHaveLength(1);
  expect(changed[0]!.label).toMatch(/^Wochenende · /);
  expect(changed[0]!.text).toBe('09:00 Uhr → 08:30 Uhr');
  expect(changeLines([{ field: 'parameters', before: { weekdays: [0, 1] }, after: { weekdays: [0, 1, 2] } }])[0]!.text).toBe('Mo, Di → Mo, Di, Mi');
});

it('says nothing when nothing differs', () => {
  expect(changeLines([{ field: 'inputs', before: undefined, after: [] }, { field: 'parameters', before: { a: 1 }, after: { a: 1 } }])).toEqual([]);
});
