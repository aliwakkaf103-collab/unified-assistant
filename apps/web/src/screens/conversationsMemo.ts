// Pure helpers for ConversationsScreen so the render path can memoize them (B034, B044).

/** Typing pause before the conversation list search hits the server (B034: 400 -> 250 ms). */
export const SEARCH_DEBOUNCE_MS = 250;

type Row = Record<string, unknown>;

/** Pinned conversations first, original order kept inside each group (Array.sort is stable in Chrome 70+). */
export function sortPinnedFirst(conversations: Row[], isPinned: (c: unknown) => boolean): Row[] {
  return [...conversations].sort((a, b) => Number(isPinned(b)) - Number(isPinned(a)));
}

/** In-conversation search: keep bubbles whose text contains the query (case-insensitive). */
export function filterMessages(messages: Row[], query: string): Row[] {
  const q = query.trim();
  if (!q) return messages;
  const needle = q.toLowerCase();
  return messages.filter((m) => String(m.content).toLowerCase().includes(needle));
}
