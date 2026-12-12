import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { DeviceCommandList, COMMAND_STATUS_KEYS, pickDeviceId, selectableDevices, deviceSetKey } from "./DeviceCommandsPanel";

const commands = [
  { id: "c1", kind: "messages.send", status: "pending_approval", created_at: new Date().toISOString() },
  { id: "c2", kind: "device.ping", status: "queued", created_at: new Date().toISOString() },
  { id: "c3", kind: "device.sync", status: "done", result: { ok: true }, created_at: new Date().toISOString() },
];

function render(rows: Record<string, unknown>[] = commands) {
  return renderToStaticMarkup(
    <I18nProvider>
      <DeviceCommandList commands={rows} lang="ar" onDecide={() => {}} />
    </I18nProvider>,
  );
}

describe("DeviceCommandList", () => {
  it("every known status has an Arabic and English label", () => {
    for (const key of Object.values(COMMAND_STATUS_KEYS)) {
      expect(TRANSLATIONS.ar[key]).toBeTruthy();
      expect(TRANSLATIONS.en[key]).toBeTruthy();
    }
  });
  it("shows approve/reject buttons named by command kind only for pending_approval rows", () => {
    const html = render();
    expect(html.match(/aria-label="[^"]*: messages\.send"/g)?.length).toBe(2);
    expect(html).not.toContain("aria-label=\"موافقة: device.ping\"");
    expect(html).not.toContain("aria-label=\"موافقة: device.sync\"");
  });
  it("renders localized status labels and the empty state", () => {
    const html = render();
    expect(html).toContain(TRANSLATIONS.ar.cmdStatusPendingApproval);
    expect(html).toContain(TRANSLATIONS.ar.cmdStatusQueued);
    expect(html).toContain(TRANSLATIONS.ar.cmdStatusDone);
    expect(render([])).toContain(TRANSLATIONS.ar.deviceCommandEmpty);
  });
});

describe("device picker", () => {
  const devs = [
    { id: "d1", device_name: "Old phone", status: "revoked" },
    { id: "d2", device_name: "Pixel", status: "active" },
    { id: "d3", device_name: "Tablet", status: "enrolled" },
  ];
  it("filters revoked devices out of the dropdown", () => {
    expect(selectableDevices(devs).map((d) => d.id)).toEqual(["d2", "d3"]);
  });
  it("keeps a still-valid selection and replaces a revoked or missing one", () => {
    const usable = selectableDevices(devs);
    expect(pickDeviceId("d3", usable)).toBe("d3");
    expect(pickDeviceId("d1", usable)).toBe("d2");
    expect(pickDeviceId("", usable)).toBe("d2");
    expect(pickDeviceId("d1", [])).toBe("");
  });
});

describe("device list auto refresh", () => {
  it("key changes when a device is enrolled or revoked, not otherwise", () => {
    const a = [{ id: "d1", status: "active" }];
    expect(deviceSetKey(a)).toBe(deviceSetKey([{ id: "d1", status: "active" }]));
    expect(deviceSetKey([...a, { id: "d2", status: "active" }])).not.toBe(deviceSetKey(a));
    expect(deviceSetKey([{ id: "d1", status: "revoked" }])).not.toBe(deviceSetKey(a));
  });
});

import { PAYLOAD_FIELDS, buildPayload } from "./deviceCommandPayload";

describe("payload per executed kind", () => {
  const good: Record<string, Record<string, string>> = {
    "device.open_app": { package: "com.whatsapp" },
    "device.notify": { text: "hi", title: "t" },
    "device.torch": { on: "false" },
    "device.vibrate": { ms: "500" },
    "device.clipboard_set": { text: "abc" },
    "device.open_url": { url: "https://example.com/x" },
    "device.ring": {},
  };
  it("covers all seven kinds and builds a valid payload for each", () => {
    expect(Object.keys(PAYLOAD_FIELDS).sort()).toEqual(Object.keys(good).sort());
    expect(buildPayload("device.open_app", good["device.open_app"])).toEqual({ ok: true, payload: { package: "com.whatsapp" } });
    expect(buildPayload("device.torch", good["device.torch"])).toEqual({ ok: true, payload: { on: false } });
    expect(buildPayload("device.vibrate", good["device.vibrate"])).toEqual({ ok: true, payload: { ms: 500 } });
    expect(buildPayload("device.notify", good["device.notify"])).toEqual({ ok: true, payload: { text: "hi", title: "t" } });
    expect(buildPayload("device.ring", {})).toEqual({ ok: true, payload: {} });
    expect(buildPayload("device.ring", { seconds: "10" })).toEqual({ ok: true, payload: { seconds: 10 } });
    expect(buildPayload("device.ping", {})).toEqual({ ok: true, payload: {} });
    for (const k of Object.keys(good)) expect(buildPayload(k, good[k]).ok).toBe(true);
  });
  it("rejects what the API would 422", () => {
    expect(buildPayload("device.vibrate", { ms: "2001" }).ok).toBe(false);
    expect(buildPayload("device.vibrate", { ms: "1.5" }).ok).toBe(false);
    expect(buildPayload("device.open_url", { url: "http://x.com" }).ok).toBe(false);
    expect(buildPayload("device.open_url", { url: "javascript:alert(1)" }).ok).toBe(false);
    expect(buildPayload("device.torch", {}).ok).toBe(false);
    expect(buildPayload("device.notify", { text: "  " }).ok).toBe(false);
    expect(buildPayload("device.ring", { seconds: "21" }).ok).toBe(false);
  });
  it("labels exist in ar and en", () => {
    for (const fs of Object.values(PAYLOAD_FIELDS)) for (const f of fs) { expect(TRANSLATIONS.ar[f.label]).toBeTruthy(); expect(TRANSLATIONS.en[f.label]).toBeTruthy(); }
  });
});

import { QUICK_ACTIONS, WHATSAPP_PACKAGE } from "./quickPhoneActions";

describe("quick phone actions", () => {
  it("every button has labels in both languages and a payload the API accepts", () => {
    for (const a of QUICK_ACTIONS) {
      expect(TRANSLATIONS.ar[a.label]).toBeTruthy();
      expect(TRANSLATIONS.en[a.label]).toBeTruthy();
      const p = a.payload("hello");
      expect(p).not.toBeNull();
      const values: Record<string, string> = {};
      for (const [k, v] of Object.entries(p as Record<string, unknown>)) values[k] = String(v);
      if (a.kind !== "device.notify") expect(buildPayload(a.kind, values).ok).toBe(true);
    }
  });
  it("covers torch on/off, ring, vibrate, notify, clipboard, WhatsApp and open URL", () => {
    expect(QUICK_ACTIONS.map((a) => a.id)).toEqual(["torch-on", "torch-off", "ring", "vibrate", "notify", "clipboard", "whatsapp", "site"]);
    expect(QUICK_ACTIONS.find((a) => a.id === "whatsapp")?.payload("")).toEqual({ package: WHATSAPP_PACKAGE });
  });
  it("clipboard needs text, notify falls back to a default", () => {
    expect(QUICK_ACTIONS.find((a) => a.id === "clipboard")?.payload("  ")).toBeNull();
    expect(QUICK_ACTIONS.find((a) => a.id === "notify")?.payload("")).toEqual({ text: "Assistant", title: "Assistant" });
  });
});

describe("plain-language box strings", () => {
  it("has Arabic and English text for every nl key", () => {
    for (const k of ["nlTitle", "nlHint", "nlPlaceholder", "nlRun", "nlThinking", "nlNoSteps", "nlNeedsConfirm"] as const) {
      expect(TRANSLATIONS.ar[k]).toBeTruthy();
      expect(TRANSLATIONS.en[k]).toBeTruthy();
    }
  });
});
