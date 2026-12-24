import { Info } from 'lucide-react';
import { useId, useRef, useState } from 'react';
import { t } from '@/i18n';

const WIDTH = 224; const EDGE = 8;

export function InlineHelp({ text }: { text: string }) {
  const id = useId(); const anchor = useRef<HTMLSpanElement>(null);
  const [hovered, setHovered] = useState(false); const [focused, setFocused] = useState(false); const [left, setLeft] = useState(0);
  // Opened near the right edge, the help moves left instead of making the page wider.
  const place = () => {
    const area = anchor.current?.closest<HTMLElement>('[role=dialog], [role=alertdialog], main') ?? document.documentElement;
    const start = anchor.current?.getBoundingClientRect().left ?? 0; const from = area.getBoundingClientRect().left;
    setLeft(Math.max(from + EDGE - start, Math.min(0, from + area.clientWidth - EDGE - WIDTH - start)));
  };
  return <span ref={anchor} className="relative inline-flex items-center" onMouseEnter={() => { place(); setHovered(true); }} onMouseLeave={() => setHovered(false)} onFocus={() => { place(); setFocused(true); }} onBlur={() => setFocused(false)}>
    <span tabIndex={0} aria-label={t('a2.read.help')} aria-describedby={id} className="inline-flex rounded-sm text-muted focus-visible:outline-2 focus-visible:outline-accent"><Info size={14} aria-hidden="true" /></span>
    {/* Closed it is for screen readers only and must not carry a size: that size would widen the page. */}
    <span id={id} role="tooltip" className={hovered || focused ? 'absolute top-full z-20 rounded-md border border-line bg-panel p-2 text-xs text-fg shadow-pop' : 'sr-only'} style={hovered || focused ? { left, width: WIDTH } : undefined}>{text}</span>
  </span>;
}
