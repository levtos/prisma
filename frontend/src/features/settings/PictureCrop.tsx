import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { t } from '@/i18n';
import { IMAGE_LIMIT } from '@/features/dayphase/looks';

/** Which square of the picture is used: its middle in shares of the picture, and how close. */
export interface Cut { x: number; y: number; zoom: number }
export const WHOLE: Cut = { x: 0.5, y: 0.5, zoom: 1 };
export const MAX_ZOOM = 6;
export const PICTURE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
/** What a browser can open without running out of memory; far above any phone photo. */
export const PICTURE_LIMIT = 60_000_000;
const SHOWN = 264;
const SIDES = [256, 224, 192, 160, 128];

const between = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));
/** The square in pixels, always inside the picture. */
export function squareOf({ width, height }: { width: number; height: number }, cut: Cut): { left: number; top: number; side: number } {
  const side = Math.min(width, height) / between(cut.zoom, 1, MAX_ZOOM);
  return { side, left: between(cut.x * width - side / 2, 0, width - side), top: between(cut.y * height - side / 2, 0, height - side) };
}
/** The same cut moved by shares of the visible square, without leaving the picture. */
export function moved(size: { width: number; height: number }, cut: Cut, right: number, down: number): Cut {
  const { left, top, side } = squareOf(size, cut);
  const next = { left: between(left + right * side, 0, size.width - side), top: between(top + down * side, 0, size.height - side) };
  return { ...cut, x: (next.left + side / 2) / size.width, y: (next.top + side / 2) / size.height };
}

/** Opens the picture the way it was taken; the camera's turn is applied here. */
export async function openPicture(file: File): Promise<ImageBitmap | 'type' | 'size' | 'broken'> {
  if (!PICTURE_TYPES.includes(file.type)) return 'type';
  if (file.size > PICTURE_LIMIT) return 'size';
  try { return await createImageBitmap(file, { imageOrientation: 'from-image' }); } catch { return 'broken'; }
}

function drawn(source: CanvasImageSource, from: { left: number; top: number; side: number }, side: number): HTMLCanvasElement {
  const canvas = document.createElement('canvas'); canvas.width = canvas.height = side;
  const context = canvas.getContext('2d')!; context.imageSmoothingQuality = 'high';
  context.drawImage(source, from.left, from.top, from.side, from.side, 0, 0, side, side);
  return canvas;
}
const bytes = (image: string) => Math.floor((image.length - image.indexOf(',') - 1) * 0.75);
/**
 * The chosen square as a small PNG. It is painted anew, so place, camera and every
 * other note of the file stay behind. Halving step by step keeps edges smooth.
 */
export function cutOut(picture: ImageBitmap, cut: Cut): string {
  let canvas = drawn(picture, squareOf(picture, cut), Math.min(2048, Math.max(SIDES[0]!, Math.round(squareOf(picture, cut).side))));
  while (canvas.width / 2 >= SIDES[0]!) canvas = drawn(canvas, { left: 0, top: 0, side: canvas.width }, Math.floor(canvas.width / 2));
  let image = '';
  for (const side of SIDES) { image = drawn(canvas, { left: 0, top: 0, side: canvas.width }, side).toDataURL('image/png'); if (bytes(image) <= IMAGE_LIMIT) break; }
  return image;
}

/** Choosing the cut with finger, mouse or arrow keys. */
export function PictureCrop({ picture, cut, onChange }: { picture: ImageBitmap; cut: Cut; onChange: (cut: Cut) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null); const [held, setHeld] = useState<{ x: number; y: number } | null>(null);
  useEffect(() => {
    const context = canvas.current?.getContext('2d'); if (!context) return;
    const { left, top, side } = squareOf(picture, cut);
    context.imageSmoothingQuality = 'high'; context.clearRect(0, 0, SHOWN * 2, SHOWN * 2);
    context.drawImage(picture, left, top, side, side, 0, 0, SHOWN * 2, SHOWN * 2);
  }, [picture, cut]);
  const drag = (event: PointerEvent<HTMLCanvasElement>) => {
    if (!held) return;
    const width = event.currentTarget.clientWidth || SHOWN;
    onChange(moved(picture, cut, (held.x - event.clientX) / width, (held.y - event.clientY) / width)); setHeld({ x: event.clientX, y: event.clientY });
  };
  const press = (event: KeyboardEvent) => {
    const step = { ArrowLeft: [-0.05, 0], ArrowRight: [0.05, 0], ArrowUp: [0, -0.05], ArrowDown: [0, 0.05] }[event.key];
    if (step) { event.preventDefault(); onChange(moved(picture, cut, step[0]!, step[1]!)); }
  };
  return <div className="grid justify-items-center gap-3">
    <canvas ref={canvas} width={SHOWN * 2} height={SHOWN * 2} tabIndex={0} role="application" aria-label={t('ux.looks.cut')} aria-describedby="picture-cut-help"
      className="w-[264px] max-w-full cursor-grab touch-none rounded-full border border-line-strong bg-raised" onKeyDown={press}
      onPointerDown={event => { event.currentTarget.setPointerCapture?.(event.pointerId); setHeld({ x: event.clientX, y: event.clientY }); }} onPointerMove={drag} onPointerUp={() => setHeld(null)} onPointerCancel={() => setHeld(null)} />
    <p id="picture-cut-help" className="ux-small">{t('ux.looks.cut.help')}</p>
    <label className="flex w-full max-w-[264px] items-center gap-3 text-sm"><span>{t('ux.looks.zoom')}</span>
      <input type="range" min={1} max={MAX_ZOOM} step={0.05} value={cut.zoom} className="min-h-11 min-w-0 flex-1 accent-accent" onChange={event => onChange({ ...cut, zoom: Number(event.target.value) })} /></label>
  </div>;
}
