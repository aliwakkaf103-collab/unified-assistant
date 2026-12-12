// Enter should submit only when it is a plain Enter press. While an IME
// (Arabic, Japanese, Chinese, Korean) composition is active, Enter confirms the
// candidate text and must not send the message. keyCode 229 covers browsers
// that report isComposing=false on the confirming keydown.
export function isPlainEnterSubmit(e: { key: string; shiftKey?: boolean; isComposing?: boolean; keyCode?: number; nativeEvent?: { isComposing?: boolean } }): boolean {
  if (e.key !== "Enter" || e.shiftKey) return false;
  if (e.isComposing || e.nativeEvent?.isComposing || e.keyCode === 229) return false;
  return true;
}

// Escape dismisses a form or panel only when it is a real Escape press. During
// an IME composition Escape just cancels the candidate list and must not also
// discard what the user is typing.
export function isEscapeDismiss(e: { key: string; isComposing?: boolean; keyCode?: number; nativeEvent?: { isComposing?: boolean } }): boolean {
  return e.key === "Escape" && !e.isComposing && !e.nativeEvent?.isComposing && e.keyCode !== 229;
}

// Sidebar arrow-key navigation (W10). Up/Down move between the nav items and
// wrap at both ends; Home/End jump to the first/last item. Any other key, or
// a modified press (Ctrl/Alt/Meta), returns null so Tab and shortcuts keep
// their native behaviour. Returns the index to focus, or null.
export function nextNavIndex(
  e: { key: string; ctrlKey?: boolean; altKey?: boolean; metaKey?: boolean },
  current: number,
  count: number,
): number | null {
  if (count <= 0 || e.ctrlKey || e.altKey || e.metaKey) return null;
  if (e.key === "Home") return 0;
  if (e.key === "End") return count - 1;
  if (current < 0) return e.key === "ArrowDown" ? 0 : e.key === "ArrowUp" ? count - 1 : null;
  if (e.key === "ArrowDown") return (current + 1) % count;
  if (e.key === "ArrowUp") return (current - 1 + count) % count;
  return null;
}
