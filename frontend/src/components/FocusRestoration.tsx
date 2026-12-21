import { useEffect, useRef } from 'react';
import { useLocation, useNavigationType } from 'react-router';

const identity = (element: Element) => element instanceof HTMLAnchorElement ? `a:${element.getAttribute('href')}` : `b:${element.getAttribute('aria-label') ?? element.textContent?.trim()}`;
const find = (root: HTMLElement, id: string) => [...root.querySelectorAll<HTMLElement>('a[href],button')].find(element => identity(element) === id);

/**
 * "Zurück" restores the keyboard focus: the link or button that opened the next
 * page is remembered per history entry and focused again when that entry returns
 * (filters and scroll position are restored by their own mechanisms).
 */
export function FocusRestoration() {
  const location = useLocation();
  const type = useNavigationType();
  const remembered = useRef(new Map<string, string>());
  const current = useRef(location.key);
  current.current = location.key;

  useEffect(() => {
    const main = document.getElementById('main');
    if (!main) return;
    const remember = (event: Event) => {
      const activator = (event.target as Element | null)?.closest('a[href],button');
      if (!activator || !main.contains(activator)) return;
      remembered.current.set(current.current, identity(activator));
      if (remembered.current.size > 100) remembered.current.delete(remembered.current.keys().next().value!);
    };
    main.addEventListener('click', remember, true);
    return () => main.removeEventListener('click', remember, true);
  }, []);

  useEffect(() => {
    const id = type === 'POP' ? remembered.current.get(location.key) : undefined;
    const content = document.getElementById('route-content');
    if (!id || !content) return;
    const attempt = () => {
      const target = find(content, id);
      if (!target) return false;
      target.focus({ preventScroll: true });
      return true;
    };
    if (attempt()) return;
    // Lazy pages and queries render a moment later: wait for the element, but not forever.
    const observer = new MutationObserver(() => { if (attempt()) observer.disconnect(); });
    observer.observe(content, { childList: true, subtree: true });
    const stop = setTimeout(() => observer.disconnect(), 4000);
    return () => { observer.disconnect(); clearTimeout(stop); };
  }, [location.key, type]);
  return null;
}
