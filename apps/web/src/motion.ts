/** Reduced-motion helpers. CSS `scroll-behavior: auto` does not override an explicit
 * `behavior: "smooth"` passed from script, so programmatic scrolls go through here. */
export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function scrollBehavior(): ScrollBehavior {
  return prefersReducedMotion() ? "auto" : "smooth";
}
