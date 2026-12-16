// @vitest-environment jsdom
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { AttachmentChips } from "./AttachmentChips";
import type { PendingAttachment } from "./attachmentsApi";

const mk = (status: PendingAttachment["status"]): PendingAttachment => ({ localId: "a", kind: "document", filename: "f.pdf", mime_type: "application/pdf", size_bytes: 1, status });
const html = (s: PendingAttachment["status"]) => renderToStaticMarkup(<I18nProvider><AttachmentChips items={[mk(s)]} onRemove={() => undefined} onRetry={() => undefined} /></I18nProvider>);

describe("attachment chip status is announced", () => {
  it("failed upload is an alert", () => {
    expect(html("error")).toMatch(/role="alert"[^>]*>|<span[^>]*attach-status-error[^>]*role="alert"/);
  });
  it("uploading is a polite status", () => {
    expect(html("uploading")).toMatch(/class="attach-status" role="status"/);
  });
  it("ready chip has neither", () => {
    expect(html("ready")).not.toMatch(/role="(alert|status)"/);
  });
});
