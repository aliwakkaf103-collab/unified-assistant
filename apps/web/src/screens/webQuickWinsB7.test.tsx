// @vitest-environment jsdom
import React, { act } from "react";
// @ts-expect-error -- @types/node is not installed; vitest resolves node builtins fine
import { readFileSync } from "node:fs";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
// vitest processes .css imports (even ?raw) into empty modules in this config, so read the file.
const globalCss = readFileSync("src/styles/global.css", "utf8");
import conversationsSource from "./ConversationsScreen.tsx?raw";
import { I18nProvider } from "../i18n/I18nContext";
import { DashboardScreen } from "./CoreScreens";
import { QuickCapture } from "../wave8/QuickCapture";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe("B007: dashboard cold-start skeletons", () => {
  it("loading shows aria-busy skeleton blocks with the real card titles", async () => {
    const el = document.createElement("div");
    document.body.appendChild(el);
    const root = createRoot(el);
    await act(async () => {
      root.render(
        <I18nProvider>
          <DashboardScreen loading projects={[]} agents={[]} tasks={[]} approvals={[]} budget={null} audits={[]} onReload={async () => undefined} onGoToApprovals={() => undefined} />
        </I18nProvider>,
      );
    });
    expect(el.querySelector(".dashboard")!.getAttribute("aria-busy")).toBe("true");
    expect(el.querySelectorAll(".skeleton").length).toBeGreaterThanOrEqual(5);
    expect(el.querySelectorAll(".skeleton-kpi").length).toBe(4);
    // Real titles render next to the skeletons, no fake "0" KPI values.
    expect(el.querySelectorAll(".kpi-value").length).toBe(0);
    await act(async () => { root.unmount(); });
    el.remove();
  });

  it("not loading renders the real KPI values", async () => {
    const el = document.createElement("div");
    document.body.appendChild(el);
    const root = createRoot(el);
    await act(async () => {
      root.render(
        <I18nProvider>
          <DashboardScreen projects={[{ id: 1 }]} agents={[]} tasks={[]} approvals={[]} budget={null} audits={[]} onReload={async () => undefined} onGoToApprovals={() => undefined} />
        </I18nProvider>,
      );
    });
    expect(el.querySelector(".skeleton")).toBeNull();
    expect(el.querySelectorAll(".kpi-value").length).toBe(4);
    await act(async () => { root.unmount(); });
    el.remove();
  });
});

describe("B014: Remember bubble clears the composer", () => {
  it("lifts the raised bubble above the measured composer top", async () => {
    const composer = document.createElement("div");
    composer.className = "conv-composer";
    composer.getBoundingClientRect = () => ({ top: 500, height: 180, bottom: 680, left: 0, right: 390, width: 390, x: 0, y: 500, toJSON: () => ({}) });
    document.body.appendChild(composer);
    const innerHeight = window.innerHeight;

    const el = document.createElement("div");
    document.body.appendChild(el);
    const root = createRoot(el);
    await act(async () => {
      root.render(
        <I18nProvider>
          <QuickCapture projectId="p1" open={false} raised onOpenChange={() => undefined} onSaved={() => undefined} />
        </I18nProvider>,
      );
    });
    const fab = el.querySelector<HTMLButtonElement>(".w8-fab")!;
    const expected = Math.max(128, Math.round(innerHeight - 500) + 12);
    expect(fab.style.bottom).toBe(`${expected}px`);
    await act(async () => { root.unmount(); });
    el.remove();
    composer.remove();
  });
});

describe("B015/B016: composer cap and disabled send contrast (static)", () => {
  it("composer auto-grow caps at 5 lines (122px) in JS and CSS", () => {
    expect(conversationsSource).toContain("Math.min(el.scrollHeight, 122)");
    expect(conversationsSource).not.toContain("Math.min(el.scrollHeight, 132)");
    const rule = globalCss.match(/\.conv-input \{[^}]*\}/)![0];
    expect(rule).toContain("max-height: 122px");
  });

  it("disabled primary keeps a readable muted surface, not washed-out opacity", () => {
    const rule = globalCss.match(/\.btn-primary:disabled \{[^}]*\}/)![0];
    expect(rule).toContain("opacity: 1");
    expect(rule).toContain("background: var(--border-strong)");
  });
});
