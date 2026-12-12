import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { DevicePairingControls } from "../../src/devices/DevicePairing";
import { TRANSLATIONS } from "../../src/i18n/translations";

const noop = async () => {};

describe("DevicePairingControls", () => {
  it("offers pairing code and revoke for an unpaired active device", () => {
    const html = renderToStaticMarkup(<I18nProvider><DevicePairingControls device={{ id: "d1", status: "active" }} pairing={undefined} onChanged={noop} /></I18nProvider>);
    expect(html).toContain('data-testid="device-pairing-d1"');
    expect((html.match(/<button/g) || []).length).toBe(2);
  });
  it("shows only the revoked badge once revoked", () => {
    const html = renderToStaticMarkup(<I18nProvider><DevicePairingControls device={{ id: "d2", status: "revoked" }} pairing={undefined} onChanged={noop} /></I18nProvider>);
    expect(html).not.toContain("<button");
  });
  it("has AR and EN copy for every pairing key", () => {
    for (const k of ["devicePairCode", "devicePairCodeShownOnce", "deviceWorkspaceSlug", "devicePaired", "deviceNotPaired", "deviceRevoke", "deviceRevoked", "confirmRevokeDeviceMsg"]) {
      expect((TRANSLATIONS.ar as Record<string, string>)[k]).toBeTruthy();
      expect((TRANSLATIONS.en as Record<string, string>)[k]).toBeTruthy();
    }
  });
});
