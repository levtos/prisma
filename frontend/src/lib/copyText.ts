export async function copyText(text: string, visibleText?: HTMLElement | null): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // In insecure contexts or restricted frames, copy the visible selection.
    // Never put hidden credentials into the document for this fallback.
    if (!visibleText || visibleText.textContent !== text) return false;
    const selection = window.getSelection();
    if (!selection) return false;
    try {
      selection.selectAllChildren(visibleText);
      if (!document.execCommand('copy')) return false;
      selection.removeAllRanges();
      return true;
    } catch {
      return false;
    }
  }
}
