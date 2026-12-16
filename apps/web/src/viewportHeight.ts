import { useEffect } from "react";

/** Below this visible height (soft keyboard, split screen) the chat drops its topbar and title row. */
export const SHORT_VIEWPORT_PX = 480;

/**
 * Publish the real visible height as --app-h (px) and an `vh-short` class on <html>.
 *
 * Why not CSS: in the Android WebView shell (Chrome 83) the CSS viewport height can resolve to ~0 at
 * layout time while window.innerHeight is right (751px). 100vh then computes to 0 (the immersive chat
 * shell collapsed to height 0) and (max-height: ...) media queries match on a tall screen. Nothing in
 * the layout may depend on vh units or height media queries for sizing; this JS value is the source.
 */
export function applyViewportHeight(doc: Document = document, win: Window = window): number {
  const vv = win.visualViewport;
  const h = Math.round(vv && vv.height > 0 ? vv.height : win.innerHeight);
  if (!(h > 0)) return 0;
  doc.documentElement.style.setProperty("--app-h", `${h}px`);
  doc.documentElement.style.setProperty("--vh", `${h / 100}px`); // 1vh replacement: calc(var(--vh, 1vh) * N)
  doc.documentElement.classList.toggle("vh-short", h < SHORT_VIEWPORT_PX);
  return h;
}

export function useViewportHeightVars(): void {
  useEffect(() => {
    const run = () => { applyViewportHeight(); };
    run();
    window.addEventListener("resize", run);
    window.addEventListener("orientationchange", run);
    const vv = window.visualViewport;
    if (vv) vv.addEventListener("resize", run);
    // WebViews often report a zero height on first layout: re-measure shortly after.
    const timers = [100, 500, 1500].map((ms) => window.setTimeout(run, ms));
    return () => {
      window.removeEventListener("resize", run);
      window.removeEventListener("orientationchange", run);
      if (vv) vv.removeEventListener("resize", run);
      timers.forEach((id) => window.clearTimeout(id));
    };
  }, []);
}
