// Pure scroll helpers for the chat thread (W20).

export interface ScrollSnapshot {
  firstId: string | null;
  scrollHeight: number;
  scrollTop: number;
}

/** True when the reader is scrolled up by more than one viewport from the bottom. */
export function scrolledUpMoreThanScreen(scrollHeight: number, scrollTop: number, clientHeight: number): boolean {
  return scrollHeight - scrollTop - clientHeight > Math.max(clientHeight, 1);
}

/**
 * When older messages were prepended (the previously first message is still present
 * but no longer first), return the scrollTop that keeps the same message in view.
 * Returns null when this was not a prepend.
 */
export function scrollTopAfterPrepend(prev: ScrollSnapshot | null, ids: string[], newScrollHeight: number): number | null {
  if (!prev || prev.firstId === null || ids.length === 0) return null;
  if (ids[0] === prev.firstId) return null;
  if (!ids.includes(prev.firstId)) return null;
  return prev.scrollTop + (newScrollHeight - prev.scrollHeight);
}
