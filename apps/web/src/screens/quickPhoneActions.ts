import type { TranslationKey } from "../i18n/translations";

// One-tap phone control buttons. Each maps to an allowlisted command the Android app executes
// (docs/android-phone-control.md). Payloads respect the limits in deviceCommandPayload.ts.
export type QuickAction = {
  id: string;
  label: TranslationKey;
  kind: string;
  payload: (text: string) => Record<string, unknown> | null;
};

export const WHATSAPP_PACKAGE = "com.whatsapp";
// "Open site" targets the origin the app is actually served from (never a
// hardcoded legacy URL). device.open_url accepts https only, so plain-http
// dev origins fall back to a placeholder instead of faking a secure URL.
const _origin = globalThis.location?.origin ?? "";
export const SITE_URL = _origin.startsWith("https://") ? `${_origin}/` : "https://localhost/";

export const QUICK_ACTIONS: QuickAction[] = [
  { id: "torch-on", label: "quickTorchOn", kind: "device.torch", payload: () => ({ on: true }) },
  { id: "torch-off", label: "quickTorchOff", kind: "device.torch", payload: () => ({ on: false }) },
  { id: "ring", label: "quickRing", kind: "device.ring", payload: () => ({ seconds: 5 }) },
  { id: "vibrate", label: "quickVibrate", kind: "device.vibrate", payload: () => ({ ms: 500 }) },
  { id: "notify", label: "quickNotify", kind: "device.notify", payload: (t) => (t.trim() ? { text: t.trim().slice(0, 300), title: "Assistant" } : { text: "Assistant", title: "Assistant" }) },
  { id: "clipboard", label: "quickClipboard", kind: "device.clipboard_set", payload: (t) => (t.trim() ? { text: t.trim().slice(0, 300) } : null) },
  { id: "whatsapp", label: "quickWhatsapp", kind: "device.open_app", payload: () => ({ package: WHATSAPP_PACKAGE }) },
  { id: "site", label: "quickOpenSite", kind: "device.open_url", payload: () => ({ url: SITE_URL }) },
];
