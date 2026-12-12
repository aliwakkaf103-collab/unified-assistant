// Wrap a polling callback so it does nothing while the tab is in the
// background. Saves battery and API calls on phones; the next visible tick
// refreshes the data.
export function whenVisible(fn: () => void): () => void {
  return () => {
    if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
    fn();
  };
}
