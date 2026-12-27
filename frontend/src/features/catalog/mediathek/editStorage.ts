/** Keep an interrupted form on this tab. The draft always requires a fresh preview. */
function storageKey(key: string) {
  return `prisma.mediathek.edit:${window.location.pathname}:${key}`;
}
export function readEdit<T>(key: string): T | undefined {
  try {
    const value = sessionStorage.getItem(storageKey(key));
    return value ? JSON.parse(value) as T : undefined;
  } catch { return undefined; }
}
export function rememberEdit<T>(key: string, value?: T) {
  try {
    if (value === undefined) sessionStorage.removeItem(storageKey(key));
    else sessionStorage.setItem(storageKey(key), JSON.stringify(value));
  } catch { /* The active form still has its inputs. */ }
}
