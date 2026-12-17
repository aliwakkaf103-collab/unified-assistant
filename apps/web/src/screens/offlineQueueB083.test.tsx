// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { setDraftScope } from "../drafts";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";

// B083: the offline/failed-send queue. A send that fails parks a retryable bubble in the
// thread (text + attachments move into it, composer clears); Retry resends the same body
// and the bubble clears on success. apiFetch is mocked: conversation create succeeds,
// the message post fails once, then succeeds.
const apiFetchMock = vi.hoisted(() => vi.fn());
vi.mock("../api/client", async (orig) => {
  const actual = await orig<typeof import("../api/client")>();
  return { ...actual, apiFetch: apiFetchMock };
});
import { ConversationsScreen } from "./ConversationsScreen";

afterEach(() => { cleanup(); setDraftScope(""); });

function json(body: unknown) {
  return Promise.resolve(body);
}

describe("B083: failed send parks a retryable bubble", () => {
  beforeEach(() => {
    localStorage.clear();
    setDraftScope("offline-fixture-account");
    apiFetchMock.mockReset();
    apiFetchMock.mockImplementation((path: string, opts?: { method?: string }) => {
      if (path === "/conversations" && opts?.method === "POST") return json({ id: "c1" });
      if (path.startsWith("/conversations/c1/messages") && !opts?.method) return json({ items: [] });
      if (path === "/conversations/c1/read") return json({});
      return json({});
    });
  });

  it("failed send parks the bubble, retry resends and clears it", async () => {
    let messageAttempts = 0;
    const bodies: string[] = [];
    apiFetchMock.mockImplementation((path: string, opts?: { method?: string; body?: string }) => {
      if (path === "/conversations" && opts?.method === "POST") return json({ id: "c1" });
      if (path === "/conversations/c1/messages" && opts?.method === "POST") {
        messageAttempts += 1;
        bodies.push(JSON.parse(opts.body ?? "{}").content);
        if (messageAttempts === 1) return Promise.reject(new Error("network down"));
        return json({ id: "m1" });
      }
      if (path.startsWith("/conversations/c1/messages")) return json({ items: [] });
      return json({});
    });

    render(
      <I18nProvider>
        <ConversationsScreen projectId="p1" conversations={[]} onReload={async () => undefined} startView="chat" />
      </I18nProvider>,
    );

    const composer = await screen.findByRole("textbox");
    fireEvent.change(composer, { target: { value: "رسالة أثناء الانقطاع" } });
    const form = composer.closest("form")!;
    const sendBtn = form.querySelector("button[type=submit]") as HTMLButtonElement;
    expect(sendBtn).not.toBeNull();
    await act(async () => { fireEvent.click(sendBtn); });

    // Failed bubble parked with the text; composer cleared so Send cannot duplicate it.
    const failed = await screen.findByText("رسالة أثناء الانقطاع");
    expect(failed.closest(".msg-failed")).not.toBeNull();
    expect((composer as HTMLTextAreaElement).value).toBe("");
    expect(messageAttempts).toBe(1);

    // Retry resends the SAME body; on success the bubble and its actions disappear.
    const actions = document.querySelector(".msg-failed-actions")!;
    const retry = Array.from(actions.querySelectorAll("button")).find((b) => b.textContent === TRANSLATIONS.ar.retry)!;
    expect(retry).toBeDefined();
    await act(async () => { fireEvent.click(retry); });
    expect(messageAttempts).toBe(2);
    expect(bodies).toEqual(["رسالة أثناء الانقطاع", "رسالة أثناء الانقطاع"]);
    expect(document.querySelector(".msg-failed")).toBeNull();
  });
});
