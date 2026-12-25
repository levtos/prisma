import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PersonFigure } from '@/features/dayphase/DayBar';
import type { DayPerson } from '@/features/dayphase/people';
import { MAX_ZOOM, moved, openPicture, squareOf, WHOLE } from './PictureCrop';

const person: DayPerson = { id: 'mika', name: 'mika', state: 'home', colour: 1, contractId: 'presence.mika.location' };
const photo = { width: 4000, height: 3000 };
afterEach(() => vi.unstubAllGlobals());

describe('a person on the day bar (#346)', () => {
  it('shows the first letter without a picture and the state in every case', () => {
    render(<><PersonFigure person={person} /><PersonFigure person={{ ...person, id: 'you', name: '', state: 'asleep' }} /><PersonFigure person={{ ...person, id: 'other', name: 'ömer', state: 'away', image: 'data:image/png;base64,AAAA' }} /></>);
    const [home, you, away] = screen.getAllByRole('img') as [HTMLElement, HTMLElement, HTMLElement];
    expect(home).toHaveTextContent('M'); expect(you).toHaveTextContent('D');
    expect([home, you, away].map(item => item.dataset.state)).toEqual(['home', 'asleep', 'away']);
    expect(home.querySelector('.ux-person-state')).toBeNull(); expect(you.querySelector('.ux-person-state')).not.toBeNull();
    expect(away.querySelector('img')).not.toBeNull(); expect(away).toHaveTextContent('');
  });
});

describe('choosing the cut', () => {
  it('starts with the largest square in the middle and never leaves the picture', () => {
    expect(squareOf(photo, WHOLE)).toEqual({ side: 3000, left: 500, top: 0 });
    expect(squareOf(photo, moved(photo, WHOLE, 5, 5))).toEqual({ side: 3000, left: 1000, top: 0 });
    const close = moved(photo, { ...WHOLE, zoom: 2 }, -9, 9); expect(squareOf(photo, close)).toEqual({ side: 1500, left: 0, top: 1500 });
    expect(squareOf(photo, { ...WHOLE, zoom: 99 }).side).toBe(3000 / MAX_ZOOM);
  });
  it('opens a phone photo of any usual size and says why another file cannot be used', async () => {
    const open = vi.fn().mockResolvedValue(photo); vi.stubGlobal('createImageBitmap', open);
    const big = new File([new Uint8Array(12_000_000)], 'a.jpg', { type: 'image/jpeg' });
    expect(await openPicture(big)).toBe(photo); expect(open).toHaveBeenCalledWith(big, { imageOrientation: 'from-image' });
    expect(await openPicture(new File(['x'], 'a.gif', { type: 'image/gif' }))).toBe('type');
    open.mockRejectedValue(new Error('no picture')); expect(await openPicture(new File(['x'], 'a.png', { type: 'image/png' }))).toBe('broken');
  });
});
