export interface PostHogClient {
  identify: (distinctId: string) => void;
  reset: () => void;
  capture: (event: string, properties?: Record<string, unknown>) => void;
  get_distinct_id?: () => string;
  get_session_id?: () => string;
  init: (projectToken: string, options: Record<string, unknown>) => void;
  __loaded?: boolean;
}

interface PostHogQueue extends PostHogClient {
  [key: string]: unknown;
  __SV?: number;
  _i?: unknown[][];
  people?: Record<string, unknown>;
  push: (...items: unknown[]) => number;
}

declare global {
  interface Window {
    posthog?: PostHogQueue;
  }
}

interface AnalyticsConfig {
  enabled?: boolean;
  projectToken?: string;
  project_token?: string;
  host?: string;
}

async function fetchConfig(path: string): Promise<AnalyticsConfig | null> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 1800);
  try {
    const response = await fetch(path, { cache: "no-store", signal: controller.signal });
    if (!response.ok) return null;
    const payload = (await response.json()) as { data?: AnalyticsConfig } & AnalyticsConfig;
    return payload.data || payload;
  } catch {
    return null;
  } finally {
    window.clearTimeout(timeout);
  }
}

let stubInstalled = false;

// Installs the standard PostHog queue stub (window.posthog as an array with
// queuing methods) WITHOUT loading array.js. Events, identifies and resets
// captured before init land in the queue and are replayed by array.js once
// init injects the real library, so early-boot events are not lost.
export function ensurePostHogStub(): PostHogQueue | null {
  if (typeof window === "undefined") return null;
  const globalWindow = window as Window & { posthog?: PostHogQueue };
  if (globalWindow.posthog?.__loaded) return globalWindow.posthog ?? null;
  if (stubInstalled && globalWindow.posthog) return globalWindow.posthog;

  const queue = globalWindow.posthog || ([] as unknown as PostHogQueue);
  globalWindow.posthog = queue;
  queue._i = queue._i || [];
  queue.people = queue.people || {};

  let script: HTMLScriptElement | null = null;
  queue.init = (token: string, options: Record<string, unknown>, name?: string) => {
    if (!script) {
      script = document.createElement("script");
      script.type = "text/javascript";
      script.crossOrigin = "anonymous";
      script.async = true;
      script.src = String(options.api_host).replace(".i.posthog.com", "-assets.i.posthog.com") + "/static/array.js";
      script.onerror = () => { script = null; };
      const firstScript = document.getElementsByTagName("script")[0];
      if (firstScript?.parentNode) firstScript.parentNode.insertBefore(script, firstScript);
      else document.head.appendChild(script);
    }

    const instanceName = name || "posthog";
    queue._i?.push([token, options, instanceName]);
  };

  const methods = "capture captureException identify reset register register_once register_for_session unregister unregister_for_session getFeatureFlag getFeatureFlagResult isFeatureEnabled reloadFeatureFlags updateEarlyAccessFeatureEnrollment getEarlyAccessFeatures on onFeatureFlags onSessionId getSurveys getActiveMatchingSurveys renderSurvey canRenderSurvey getNextSurveyStep setPersonProperties group resetGroups setPersonPropertiesForFlags resetPersonPropertiesForFlags setGroupPropertiesForFlags get_distinct_id getGroups get_session_id get_session_replay_url alias set_config startSessionRecording stopSessionRecording sessionRecordingStarted loadToolbar get_property getSessionProperty createPersonProfile opt_in_capturing opt_out_capturing has_opted_in_capturing has_opted_out_capturing clear_opt_in_out_capturing debug".split(" ");

  for (const method of methods) {
    queue[method] = (...args: unknown[]) => queue.push([method, ...args]);
  }

  queue.__SV = 1;
  stubInstalled = true;
  return queue;
}

type CapturedEvent = { event?: string; properties?: Record<string, unknown> } & Record<string, unknown>;

// Browsers word a dropped connection differently. These are offline, ad-blocker or sleeping-phone noise: the app
// already reports real unreachable-API cases itself (web_error api_failure), so the exception autocapture is dropped.
const NETWORK_NOISE = /^(failed to fetch|load failed|networkerror when attempting to fetch resource\.?|the network connection was lost\.?|network request failed|the internet connection appears to be offline\.?)$/i;

export function isNetworkNoise(event: CapturedEvent | null): boolean {
  if (!event || event.event !== "$exception") return false;
  const props = (event.properties || {}) as Record<string, unknown>;
  const values: unknown[] = [props.$exception_message];
  const list = props.$exception_list;
  if (Array.isArray(list)) for (const item of list) values.push((item as { value?: unknown } | null)?.value);
  const texts = values.filter((v): v is string => typeof v === "string" && v.trim() !== "");
  return texts.length > 0 && texts.every((v) => NETWORK_NOISE.test(v.trim()));
}

/** PostHog before_send: drop query strings, hashes and referrers so tokens or ids in URLs never leave. */
export function scrubEvent(event: CapturedEvent | null): CapturedEvent | null {
  if (isNetworkNoise(event)) return null;
  const props = event?.properties;
  if (!props) return event;
  for (const key of ["$current_url", "$referrer", "$initial_referrer", "$initial_current_url"]) {
    const val = props[key];
    if (typeof val === "string") props[key] = val.split("?")[0].split("#")[0];
  }
  return event;
}

function installPostHog(projectToken: string, host: string): void {
  const queue = ensurePostHogStub();
  if (!queue || queue.__loaded) return;
  queue.init(projectToken, {
    api_host: host,
    defaults: "2026-08-30",
    disable_surveys: true,
    // Privacy: no click/text autocapture and no session replay, because chat content is on screen.
    autocapture: false,
    disable_session_recording: true,
    mask_all_text: true,
    mask_all_element_attributes: true,
    before_send: scrubEvent,
  });
}

export async function initializePostHog(): Promise<void> {
  let projectToken = import.meta.env.VITE_POSTHOG_PROJECT_TOKEN?.trim() || "";
  let host = import.meta.env.VITE_POSTHOG_HOST?.trim() || "https://us.i.posthog.com";

  if (!projectToken) {
    const pagesConfig = await fetchConfig("/analytics-config");
    if (pagesConfig?.enabled && (pagesConfig.projectToken || pagesConfig.project_token)) {
      projectToken = (pagesConfig.projectToken || pagesConfig.project_token || "").trim();
      host = pagesConfig.host?.trim() || host;
    }
  }

  if (!projectToken) {
    const apiBase = (import.meta.env.VITE_API_URL || "/api/v1").replace(/\/+$/, "");
    const apiConfig = await fetchConfig(`${apiBase}/analytics/config`);
    if (apiConfig?.enabled && (apiConfig.projectToken || apiConfig.project_token)) {
      projectToken = (apiConfig.projectToken || apiConfig.project_token || "").trim();
      host = apiConfig.host?.trim() || host;
    }
  }

  if (!projectToken) {
    if (import.meta.env.DEV) console.warn("PostHog is not configured; analytics events will not be sent.");
    return;
  }

  installPostHog(projectToken, host);
}

export function identifyUser(distinctId: string): void {
  if (!distinctId) return;
  ensurePostHogStub()?.identify(distinctId);
}

export function resetAnalytics(): void {
  ensurePostHogStub()?.reset();
}

export function captureEvent(event: string, properties: Record<string, unknown> = {}): void {
  ensurePostHogStub()?.capture(event, properties);
}
