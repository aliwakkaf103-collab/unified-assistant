import { describe, expect, it } from "vitest";
import { buildPayload, payloadFieldsFor } from "./deviceCommandPayload";

describe("deviceCommandPayload", () => {
  it("returns no fields for an unknown command kind", () => {
    expect(payloadFieldsFor("device.nope")).toEqual([]);
    const r = buildPayload("device.nope", {});
    expect(r).toEqual({ ok: true, payload: {} });
  });

  it("builds a valid open_app payload and keeps the package value LTR-clean", () => {
    const r = buildPayload("device.open_app", { package: " com.example.app " });
    expect(r).toEqual({ ok: true, payload: { package: "com.example.app" } });
  });

  it("fails the first missing required field by name", () => {
    const r = buildPayload("device.notify", { title: "hi" });
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.field.name).toBe("text");
  });

  it("omits optional fields left blank", () => {
    const r = buildPayload("device.notify", { text: "ping" });
    expect(r).toEqual({ ok: true, payload: { text: "ping" } });
  });

  it("parses bools strictly: only true/false are accepted", () => {
    expect(buildPayload("device.torch", { on: "true" })).toEqual({ ok: true, payload: { on: true } });
    expect(buildPayload("device.torch", { on: "false" })).toEqual({ ok: true, payload: { on: false } });
    for (const bad of ["1", "yes", "True", "on"]) {
      const r = buildPayload("device.torch", { on: bad });
      expect(r.ok).toBe(false);
    }
  });

  it("enforces int bounds that mirror the API policy (vibrate 1..2000 ms)", () => {
    expect(buildPayload("device.vibrate", { ms: "250" })).toEqual({ ok: true, payload: { ms: 250 } });
    for (const bad of ["0", "2001", "-5", "2.5", "abc", "١٢٣"]) {
      const r = buildPayload("device.vibrate", { ms: bad });
      expect(r.ok).toBe(false);
    }
  });

  it("enforces optional int bounds (ring 1..20 s) but allows blank", () => {
    expect(buildPayload("device.ring", {})).toEqual({ ok: true, payload: {} });
    expect(buildPayload("device.ring", { seconds: "21" }).ok).toBe(false);
  });

  it("requires https URLs and rejects oversized text", () => {
    expect(buildPayload("device.open_url", { url: "https://example.com/x" })).toEqual({
      ok: true,
      payload: { url: "https://example.com/x" },
    });
    for (const bad of ["http://example.com", "ftp://x", "example.com"]) {
      expect(buildPayload("device.open_url", { url: bad }).ok).toBe(false);
    }
    expect(buildPayload("device.notify", { text: "x".repeat(301) }).ok).toBe(false);
    expect(buildPayload("device.notify", { text: "x".repeat(300) }).ok).toBe(true);
  });
});
