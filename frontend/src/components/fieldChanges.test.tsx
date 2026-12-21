import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { FieldChanges, listChanges } from './FieldChanges';

const link = (name: string, ref: string) => ({ name, ref });

it('describes a patched list as what is new, changed and gone instead of printing the whole list', () => {
  const before = [link('Dusche', 'quelle.a'), link('Fenster', 'quelle.b')];
  const after = [link('Dusche', 'quelle.a'), link('Fenster', 'quelle.c'), link('Etagentür', 'quelle.d')];
  expect(listChanges(before, after)).toEqual({ added: ['Etagentür → quelle.d'], removed: [], changed: ['Fenster → quelle.c'] });
  render(<FieldChanges changes={[{ field: 'inputs', before, after }]} />);
  expect(screen.getByText('Neu: Etagentür → quelle.d')).toBeVisible();
  expect(screen.getByText('Geändert: Fenster → quelle.c')).toBeVisible();
  expect(screen.queryByText(/"name"/)).not.toBeInTheDocument();
  expect(screen.queryByText('Dusche → quelle.a')).not.toBeInTheDocument();
});

it('keeps plain values as before → after and compares unnamed lists by content', () => {
  expect(listChanges(['a', 'b'], ['b', 'c'])).toEqual({ added: ['c'], removed: ['a'], changed: [] });
  render(<FieldChanges changes={[{ field: 'enabled', before: true, after: false }]} />);
  expect(screen.getByText(/→/)).toBeVisible();
});
