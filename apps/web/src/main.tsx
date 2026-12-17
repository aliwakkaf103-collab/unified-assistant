import React from "react";
import ReactDOM from "react-dom/client";
import "./styles/global.css";
import "./styles/wave8.css";
import "./styles/wave-ar-mobile.css";
import { Wave8Root } from "./wave8/Root";
import { initializePostHog } from "./analytics";
import { registerServiceWorker } from "./pwa/registerServiceWorker";
import { installGlobalErrorReporting } from "./errorReporting";
import { loadDictionary, savedLang } from "./i18n/dictionaries";
import { installFlexGapFallback } from "./compat/flexGap";
import { installRexPasswordSetupHandoff } from "./screens/rexPasswordSetupHandoff";

function captureResetTokenBeforeAnalytics(): void {
  const fragment = window.location.hash;
  const query = fragment.includes("?") ? fragment.slice(fragment.indexOf("?") + 1) : "";
  const token = new URLSearchParams(query).get("token");
  if (!token) return;

  const resetWindow = window as Window & { __A30_PASSWORD_RESET_TOKEN__?: string };
  resetWindow.__A30_PASSWORD_RESET_TOKEN__ = token;
  // Strip the one-time credential before PostHog initializes or captures a page view.
  window.history.replaceState(null, document.title, window.location.pathname + window.location.search);
}

function captureGoogleHandoffBeforeAnalytics(): void {
  const params = new URLSearchParams(window.location.search);
  const ticket = params.get("gt");
  const gErr = params.get("google_error");
  if (!ticket && !gErr) return;
  const gw = window as Window & { __A30_GOOGLE_TICKET__?: string; __A30_GOOGLE_ERROR__?: string };
  if (ticket) gw.__A30_GOOGLE_TICKET__ = ticket;
  if (gErr) gw.__A30_GOOGLE_ERROR__ = gErr;
  // Strip the one-time ticket before PostHog initializes or captures a page view.
  window.history.replaceState(null, document.title, window.location.pathname + window.location.hash);
}

// Start the active-language dictionary download before React renders.
void loadDictionary(savedLang()).catch(() => undefined);
// Chrome 83 (the floor Android WebView) ignores flex `gap`; install the
// margin-based fallback before first paint so layout spacing survives there.
// No-op on modern browsers (feature-detected).
installFlexGapFallback();
if (import.meta.env.VITE_REX_PRIVATE_PILOT === "1") installRexPasswordSetupHandoff(window);
else captureResetTokenBeforeAnalytics();
captureGoogleHandoffBeforeAnalytics();
registerServiceWorker();
installGlobalErrorReporting();

// PostHog must not block first paint: its config fetch (up to two sequential
// requests) and the ~126 KiB array.js + surveys.js download used to gate React
// render. Render first, then initialize analytics when the browser goes idle.
// Events emitted before init are queued by the PostHog stub (see analytics.ts)
// and replayed once array.js loads, so no events are lost.
function schedulePostHogInit(): void {
  const start = () => {
    void initializePostHog();
  };
  const onIdle = () => {
    const w = window as Window & {
      requestIdleCallback?: (callback: () => void, options?: { timeout: number }) => number;
    };
    if (typeof w.requestIdleCallback === "function") {
      w.requestIdleCallback(start, { timeout: 4000 });
    } else {
      // Safari (< 15.4-era WebViews) lacks requestIdleCallback.
      window.setTimeout(start, 1500);
    }
  };
  // Wait for the load event as well as idle: an idle callback can fire before
  // first paint, and injecting array.js that early puts its 134 KiB download in
  // the FCP/LCP network window. After `load`, the critical path is done.
  if (document.readyState === "complete") onIdle();
  else window.addEventListener("load", onIdle, { once: true });
}

function bootstrap() {
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <Wave8Root />
    </React.StrictMode>,
  );
  schedulePostHogInit();
}

bootstrap();
