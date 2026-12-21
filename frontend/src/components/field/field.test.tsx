import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { LocalMask, Mask, MaskProvider, type MaskProps } from './mask';
import { fieldFromSpec, initialValues, parseNumber, typedValue, validateAll, validateField, type FieldErrors, type FieldModel, type FieldValues } from './model';

const percent: FieldModel = { name: 'share', kind: 'number', label: 'Anteil', help: 'Wähle, wie viel Zeit die Phase bekommt.', unit: '%', required: true, minimum: 0, maximum: 100 };
const parts: FieldModel = { name: 'parts', kind: 'integer', label: 'Teile', help: 'Mehr Teile bedeuten mehr Zeit.', exclusiveMinimum: 0, messages: { exclusiveMinimum: 'Diese Phase braucht Zeit – gib eine Zahl größer als null ein.' } };

function Harness({ fields, initial = {} }: { fields: FieldModel[]; initial?: FieldValues }) {
  const [values, setValues] = useState<FieldValues>({ ...initialValues(fields), ...initial });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [token, setToken] = useState(0);
  return <>
    <Mask fields={fields} values={values} errors={errors} onChange={(name, value) => setValues(current => ({ ...current, [name]: value }))} focusErrorToken={token} />
    <button type="button" onClick={() => { setErrors(validateAll(fields, values)); setToken(value => value + 1); }}>Prüfen</button>
  </>;
}

describe('field model', () => {
  it('parses a decimal comma and rejects text', () => {
    expect(parseNumber('12,5')).toBe(12.5);
    expect(parseNumber(' 7 ')).toBe(7);
    expect(parseNumber('1e3')).toBeNull();
    expect(parseNumber('abc')).toBeNull();
    expect(typedValue(percent, '12,5')).toBe(12.5);
    expect(typedValue(percent, '')).toBeUndefined();
  });
  it('names the field and the bound in one sentence per problem', () => {
    expect(validateField(percent, '')[0]?.message).toBe('Bitte gib „Anteil“ an.');
    expect(validateField(percent, 'viel')[0]?.message).toContain('muss eine Zahl sein');
    expect(validateField(percent, '101')[0]?.message).toBe('„Anteil“ ist zu groß – wähle höchstens 100 %.');
    expect(validateField(percent, '-1')[0]?.message).toBe('„Anteil“ ist zu klein – wähle mindestens 0 %.');
    expect(validateField({ ...percent, kind: 'integer' }, '2,5')[0]?.code).toBe('integer');
    expect(validateField(percent, '50')).toEqual([]);
  });
  it('lets a field carry domain wording and treats zero as a value, not as missing', () => {
    expect(validateField(parts, '0')[0]?.message).toBe('Diese Phase braucht Zeit – gib eine Zahl größer als null ein.');
    expect(validateField(parts, '1')).toEqual([]);
    expect(validateField({ ...percent, required: true }, '0')).toEqual([]);
  });
  it('builds a model from an interface-1 field description', () => {
    expect(fieldFromSpec('digits', { type: 'integer', label: 'Nachkommastellen', help: 'Wähle die Genauigkeit.', minimum: 0, maximum: 2, default: 0 })).toMatchObject({ kind: 'integer', maximum: 2, default: 0 });
    expect(initialValues([fieldFromSpec('digits', { type: 'integer', label: 'a', help: 'b', default: 0 })])).toEqual({ digits: '0' });
  });
});

describe('mask', () => {
  it('opens help by tap and by keyboard and keeps the unit in the description', async () => {
    const user = userEvent.setup();
    render(<Harness fields={[percent]} />);
    const field = screen.getByRole('textbox', { name: /Anteil/ });
    expect(field).toHaveAccessibleDescription('%');
    const help = screen.getByRole('button', { name: 'Hilfe zu Anteil' });
    expect(help).toHaveAttribute('aria-expanded', 'false');
    await user.click(help);
    expect(help).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(percent.help)).toBeVisible();
    expect(field).toHaveAccessibleDescription(`% ${percent.help}`);
    help.focus();
    await user.keyboard('{Enter}');
    expect(help).toHaveAttribute('aria-expanded', 'false');
    await user.keyboard(' ');
    expect(help).toHaveAttribute('aria-expanded', 'true');
  });

  it('shows the error at the field, links it to the control and moves focus to the first one', async () => {
    const user = userEvent.setup();
    render(<Harness fields={[percent, parts]} initial={{ share: '120', parts: '0' }} />);
    await user.click(screen.getByRole('button', { name: 'Prüfen' }));
    const share = screen.getByRole('textbox', { name: /Anteil/ });
    const alert = within(share.closest('[data-field]') as HTMLElement).getByRole('alert');
    expect(alert).toHaveTextContent('„Anteil“ ist zu groß – wähle höchstens 100 %.');
    expect(share).toHaveAttribute('aria-invalid', 'true');
    expect(share.getAttribute('aria-describedby')).toContain(alert.id);
    expect(share).toHaveFocus();
    const summary = screen.getByText('2 Angaben brauchen deine Aufmerksamkeit.');
    expect(summary).toBeVisible();
    await user.click(screen.getByRole('button', { name: /Teile: Diese Phase braucht Zeit/ }));
    expect(screen.getByRole('textbox', { name: /Teile/ })).toHaveFocus();
    await user.clear(screen.getByRole('textbox', { name: /Teile/ }));
    await user.type(screen.getByRole('textbox', { name: /Teile/ }), '3');
    await user.clear(share);
    await user.type(share, '40,5');
    await user.click(screen.getByRole('button', { name: 'Prüfen' }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('has 44 px touch targets for help, controls and error links', async () => {
    render(<Harness fields={[percent]} />);
    expect(screen.getByRole('button', { name: 'Hilfe zu Anteil' }).className).toContain('min-h-11');
    expect(screen.getByRole('button', { name: 'Hilfe zu Anteil' }).className).toContain('min-w-11');
    expect(screen.getByRole('textbox', { name: /Anteil/ }).className).toContain('min-h-11');
  });

  it('can be replaced by another mask without touching the caller', () => {
    const Replacement = ({ fields }: MaskProps) => <p data-testid="custom">{fields.length} Felder</p>;
    render(<MaskProvider value={Replacement}><Mask fields={[percent, parts]} values={{}} errors={{}} onChange={() => {}} /></MaskProvider>);
    expect(screen.getByTestId('custom')).toHaveTextContent('2 Felder');
    render(<LocalMask fields={[percent]} values={{}} errors={{}} onChange={() => {}} />);
    expect(screen.getByRole('textbox', { name: /Anteil/ })).toBeInTheDocument();
  });
});
