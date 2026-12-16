import type { TranslationKey } from "../i18n/translations";

// Payload fields per executed device command kind. Limits mirror the API's
// validate_command_payload (apps/api/app/device_command_policy.py).
export type PayloadField = {
  name: string;
  label: TranslationKey;
  type: "text" | "int" | "bool" | "url";
  required: boolean;
  max?: number;
  min?: number;
  ltr?: boolean;
};

export const PAYLOAD_FIELDS: Record<string, PayloadField[]> = {
  "device.open_app": [{ name: "package", label: "cmdPayloadPackage", type: "text", required: true, max: 150, ltr: true }],
  "device.notify": [
    { name: "text", label: "cmdPayloadText", type: "text", required: true, max: 300 },
    { name: "title", label: "cmdPayloadTitle", type: "text", required: false, max: 80 },
  ],
  "device.torch": [{ name: "on", label: "cmdPayloadOn", type: "bool", required: true }],
  "device.vibrate": [{ name: "ms", label: "cmdPayloadMs", type: "int", required: true, min: 1, max: 2000, ltr: true }],
  "device.clipboard_set": [{ name: "text", label: "cmdPayloadText", type: "text", required: true, max: 300 }],
  "device.open_url": [{ name: "url", label: "cmdPayloadUrl", type: "url", required: true, max: 2000, ltr: true }],
  "device.ring": [{ name: "seconds", label: "cmdPayloadSeconds", type: "int", required: false, min: 1, max: 20, ltr: true }],
};

export function payloadFieldsFor(kind: string): PayloadField[] {
  return PAYLOAD_FIELDS[kind] ?? [];
}

export type PayloadResult = { ok: true; payload: Record<string, unknown> } | { ok: false; field: PayloadField };

/** Turn the form's string values into the exact payload the API accepts, or name the first bad field. */
export function buildPayload(kind: string, values: Record<string, string>): PayloadResult {
  const payload: Record<string, unknown> = {};
  for (const f of payloadFieldsFor(kind)) {
    const raw = (values[f.name] ?? "").trim();
    if (!raw) {
      if (f.required) return { ok: false, field: f };
      continue;
    }
    if (f.type === "bool") {
      if (raw !== "true" && raw !== "false") return { ok: false, field: f };
      payload[f.name] = raw === "true";
    } else if (f.type === "int") {
      const n = Number(raw);
      if (!/^\d+$/.test(raw) || n < (f.min ?? 0) || n > (f.max ?? Infinity)) return { ok: false, field: f };
      payload[f.name] = n;
    } else {
      if (raw.length > (f.max ?? Infinity)) return { ok: false, field: f };
      if (f.type === "url" && !/^https:\/\/[^\s/]+/i.test(raw)) return { ok: false, field: f };
      payload[f.name] = raw;
    }
  }
  return { ok: true, payload };
}
