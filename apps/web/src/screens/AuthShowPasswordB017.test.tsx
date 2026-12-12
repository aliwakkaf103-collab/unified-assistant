// @vitest-environment jsdom
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { AuthScreen } from "./AuthScreen";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe("B017: login show-password toggle", () => {
  it("switches the password field between password and text with aria-pressed", async () => {
    const el = document.createElement("div");
    document.body.appendChild(el);
    const root = createRoot(el);
    await act(async () => { root.render(<I18nProvider><AuthScreen onAuthenticated={() => undefined} /></I18nProvider>); });

    const input = () => el.querySelector<HTMLInputElement>("#auth-password")!;
    const toggle = () => el.querySelector<HTMLButtonElement>(".password-toggle")!;

    expect(input().type).toBe("password");
    expect(toggle().getAttribute("aria-pressed")).toBe("false");
    await act(async () => { toggle().click(); });
    expect(input().type).toBe("text");
    expect(toggle().getAttribute("aria-pressed")).toBe("true");
    await act(async () => { toggle().click(); });
    expect(input().type).toBe("password");

    await act(async () => { root.unmount(); });
    el.remove();
  });
});
